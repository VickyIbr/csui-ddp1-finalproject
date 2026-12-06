import os

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import AccountRole, UserProfile
from apps.core.manage_services import create_admin_account
from apps.core.models import Announcement, SiteConfig
from apps.core.notifications import broadcast_announcement_notification

WELCOME_ANNOUNCEMENT_SLUG = 'selamat-datang-di-campumatch'


class Command(BaseCommand):
    help = 'Seed idempotent production baseline data (skills, config, announcement, optional superadmin).'

    def add_arguments(self, parser):
        parser.add_argument(
            '--superadmin-email',
            default=os.getenv('SUPERADMIN_EMAIL', ''),
            help='Email untuk akun Super Admin internal (fallback env: SUPERADMIN_EMAIL).',
        )
        parser.add_argument(
            '--superadmin-password',
            default=os.getenv('SUPERADMIN_PASSWORD', ''),
            help='Kata sandi untuk akun Super Admin internal (fallback env: SUPERADMIN_PASSWORD).',
        )
        parser.add_argument(
            '--superadmin-name',
            default=os.getenv('SUPERADMIN_NAME', 'Super Admin CampuMatch'),
            help='Nama tampilan Super Admin internal.',
        )
        parser.add_argument(
            '--skip-announcement',
            action='store_true',
            help='Lewati pembuatan pengumuman selamat datang default.',
        )

    @transaction.atomic
    def handle(self, *args, **options):
        superadmin_email = (options['superadmin_email'] or '').strip().lower()
        superadmin_password = options['superadmin_password'] or ''
        superadmin_name = (options['superadmin_name'] or 'Super Admin CampuMatch').strip()[:150]
        skip_announcement = bool(options['skip_announcement'])

        if bool(superadmin_email) != bool(superadmin_password):
            raise CommandError(
                'Berikan --superadmin-email dan --superadmin-password secara bersamaan '
                '(atau lewat env SUPERADMIN_EMAIL & SUPERADMIN_PASSWORD).'
            )

        call_command('seed_skills', stdout=self.stdout)
        config = SiteConfig.get_solo()
        if config.updated_by_id is None and not config.announcements_enabled:
            config.announcements_enabled = True
            config.save(update_fields=['announcements_enabled', 'updated_at'])

        superadmin_user = None
        if superadmin_email and superadmin_password:
            superadmin_user = self._ensure_superadmin(
                email=superadmin_email,
                password=superadmin_password,
                display_name=superadmin_name,
            )

        if not skip_announcement:
            announcement, created = Announcement.objects.get_or_create(
                slug=WELCOME_ANNOUNCEMENT_SLUG,
                defaults={
                    'title': 'Selamat Datang di CampuMatch',
                    'summary': (
                        'Lengkapi profil, pilih hingga 10 keahlian inti, dan temukan rekan tim lintas fakultas.'
                    ),
                    'content': (
                        'CampuMatch siap membantu kolaborasi proyek, kompetisi, dan riset lintas 18 fakultas. '
                        'Lengkapi profil wajibmu, susun urutan keahlian intimu agar tiga keahlian teratas tampil '
                        'di profil publik, lalu mulai jelajahi rekrutmen terbuka atau buat pengumuman timmu sendiri.'
                    ),
                    'is_published': True,
                    'author': superadmin_user,
                },
            )
            if created:
                broadcast_announcement_notification(announcement)
            status_label = 'created' if created else 'already present'
            self.stdout.write(
                self.style.SUCCESS(f'Welcome announcement ({WELCOME_ANNOUNCEMENT_SLUG}): {status_label}.')
            )

        self.stdout.write(
            self.style.SUCCESS(
                f'Production baseline ready (SiteConfig announcements={config.announcements_enabled}).'
            )
        )

    def _ensure_superadmin(self, *, email: str, password: str, display_name: str):
        User = get_user_model()
        existing = User.objects.filter(email__iexact=email).first()
        if existing is None:
            user = create_admin_account(
                email=email,
                display_name=display_name,
                account_role=AccountRole.SUPER_ADMIN,
                password=password,
            )
            UserProfile.objects.filter(user=user).update(contact_email=email)
            self.stdout.write(self.style.SUCCESS(f'Created SUPER_ADMIN account for {email}.'))
            return user

        first_name, _, last_name = display_name.partition(' ')
        existing.is_active = True
        existing.is_staff = True
        existing.is_superuser = True
        existing.first_name = first_name[:150]
        existing.last_name = last_name[:150]
        existing.set_password(password)
        existing.save(update_fields=['is_active', 'is_staff', 'is_superuser', 'first_name', 'last_name', 'password'])
        UserProfile.objects.update_or_create(
            user=existing,
            defaults={
                'account_role': AccountRole.SUPER_ADMIN,
                'display_name': display_name[:150],
                'contact_email': email,
                'slug': None,
            },
        )
        self.stdout.write(self.style.SUCCESS(f'Updated SUPER_ADMIN account for {email}.'))
        return existing
