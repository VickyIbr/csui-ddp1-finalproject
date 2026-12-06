"""Account provisioning, slim SSO UI sync, and internal admin authentication services."""

import re

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q

from apps.accounts.cas import CasError, CasUser
from apps.accounts.models import AccountRole, UserProfile
from apps.talents.validators import RESERVED_SLUGS, SLUG_RE

_INVALID_SLUG_CHARS_RE = re.compile(r'[^a-z0-9._-]+')


def _sanitize_slug_base(email_or_username: str) -> str:
    local_part = (email_or_username or '').strip().lower().split('@', 1)[0]
    cleaned = _INVALID_SLUG_CHARS_RE.sub('-', local_part)
    cleaned = re.sub(r'\.{2,}', '.', cleaned).strip('._-')
    cleaned = cleaned[:30].strip('._-')
    if len(cleaned) < 3:
        cleaned = f'{cleaned or "user"}'.ljust(3, '0')
    return cleaned


def generate_default_slug(email_or_username: str, exclude_profile_id: int | None = None) -> str:
    """Derive a unique, valid, non-reserved /@<slug>/ handle from an email or username."""
    base = _sanitize_slug_base(email_or_username)
    candidate = base
    suffix = 2

    def _is_taken(slug_val: str) -> bool:
        if (
            slug_val in RESERVED_SLUGS
            or not SLUG_RE.match(slug_val)
            or slug_val.startswith('.')
            or slug_val.endswith('.')
            or '..' in slug_val
        ):
            return True
        qs = UserProfile.objects.filter(slug=slug_val)
        if exclude_profile_id is not None:
            qs = qs.exclude(pk=exclude_profile_id)
        return qs.exists()

    while _is_taken(candidate):
        suffix_str = str(suffix)
        prefix = base[: max(0, 30 - len(suffix_str))].rstrip('._-')
        candidate = f'{prefix}{suffix_str}'.strip('._-')
        if len(candidate) < 3:
            candidate = f'user{suffix_str}'
        suffix += 1
    return candidate


@transaction.atomic
def sync_sso_user(cas_user: CasUser):
    """Create or update a campus USER account from validated CAS attributes (email & name only)."""
    username = cas_user.username.strip()
    if not username:
        raise CasError('INVALID_USER', 'CAS response did not include a username')

    User = get_user_model()
    user = User.objects.filter(username=username).first()
    if user is not None:
        existing_profile = UserProfile.objects.filter(user=user).first()
        if user.is_staff or user.is_superuser or (existing_profile is not None and existing_profile.is_admin_role):
            raise CasError(
                'ADMIN_ACCOUNT_CONFLICT',
                'Akun pengelola internal harus masuk melalui tab Admin / Super Admin, bukan SSO UI.',
            )
        if not user.is_active:
            return user
    else:
        user = User(username=username)
        user.set_unusable_password()

    full_name = (cas_user.nama or username).strip()
    first_name, _, last_name = full_name.partition(' ')
    user.first_name = first_name[:150]
    user.last_name = last_name[:150]

    resolved_email = (cas_user.email or '').strip().lower()
    fallback_email = f'{username.lower()}@ui.ac.id'
    candidate_email = resolved_email or (user.email or '').strip().lower() or fallback_email
    email_taken = User.objects.filter(email__iexact=candidate_email).exclude(pk=user.pk).exists()
    if not email_taken:
        user.email = candidate_email
    elif not user.email and not User.objects.filter(email__iexact=fallback_email).exclude(pk=user.pk).exists():
        user.email = fallback_email
    user.save()

    profile, _ = UserProfile.objects.get_or_create(
        user=user,
        defaults={'account_role': AccountRole.USER},
    )
    profile.account_role = AccountRole.USER
    if not profile.display_name.strip():
        profile.display_name = full_name[:150]
    if not profile.slug:
        slug_source = resolved_email or user.email or username
        profile.slug = generate_default_slug(slug_source, exclude_profile_id=profile.pk)

    profile.save()
    return user


def authenticate_internal_admin(request, email: str, password: str):
    """Authenticate an internal ADMIN or SUPER_ADMIN user by email and password."""
    cleaned_email = (email or '').strip().lower()
    if not cleaned_email or not password:
        return None, 'Email dan kata sandi wajib diisi.'

    User = get_user_model()
    admin_user = (
        User.objects.select_related('profile')
        .filter(email__iexact=cleaned_email)
        .filter(Q(profile__account_role__in=[AccountRole.ADMIN, AccountRole.SUPER_ADMIN]) | Q(is_superuser=True))
        .first()
    )
    if admin_user is None:
        non_admin = User.objects.filter(email__iexact=cleaned_email).first()
        if non_admin is not None and non_admin.has_usable_password() and non_admin.check_password(password):
            return None, 'Login email hanya berlaku untuk akun Admin atau Super Admin.'
        return None, 'Email atau kata sandi tidak valid.'

    if not admin_user.has_usable_password() or not admin_user.check_password(password):
        return None, 'Email atau kata sandi tidak valid.'

    if not admin_user.is_active:
        return None, 'Akun adminmu sedang tidak aktif. Hubungi Super Admin.'

    profile = getattr(admin_user, 'profile', None)
    if profile is None and admin_user.is_superuser:
        profile = UserProfile.objects.create(
            user=admin_user,
            account_role=AccountRole.SUPER_ADMIN,
            display_name=(admin_user.get_full_name() or admin_user.username)[:150],
        )
    if profile is None or not profile.is_admin_role:
        return None, 'Login email hanya berlaku untuk akun Admin atau Super Admin.'

    return admin_user, ''
