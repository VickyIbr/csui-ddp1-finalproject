import io
import json
import re
import tempfile

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.accounts.models import AccountRole, AvatarMode, UserProfile
from apps.talents.models import Skill, SkillAlias, SkillCategory, UserSkill
from apps.talents.services import (
    MAX_USER_SKILLS,
    remove_user_skill,
    reorder_user_skills,
    resolve_or_create_skill,
    search_skills,
    upsert_user_skill,
)


class TalentsServicesTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tirta.ui')
        self.other_user = User.objects.create_user(username='budi.ui')
        self.python_skill = Skill.objects.create(
            name='Python',
            category=SkillCategory.TECH,
            is_verified=True,
        )
        SkillAlias.objects.create(alias_name='Py', skill=self.python_skill)
        SkillAlias.objects.create(alias_name='Python3', skill=self.python_skill)

    def test_resolve_or_create_skill_handles_aliases_and_custom_unverified_skills(self):
        resolved_alias = resolve_or_create_skill('  py  ')
        self.assertEqual(resolved_alias.id, self.python_skill.id)

        resolved_name = resolve_or_create_skill('PYTHON')
        self.assertEqual(resolved_name.id, self.python_skill.id)

        custom = resolve_or_create_skill('  Rust Async  ')
        self.assertFalse(custom.is_verified)
        self.assertEqual(custom.name, 'Rust Async')
        self.assertEqual(resolve_or_create_skill('rust async').id, custom.id)

        with self.assertRaises(ValidationError):
            resolve_or_create_skill('   ')

        results = list(search_skills('py'))
        self.assertIn(self.python_skill, results)

    def test_upsert_key_skills_max_10_reorder_and_top_3(self):
        first = upsert_user_skill(self.user, 'Py')
        self.assertEqual(first.skill_id, self.python_skill.id)
        self.assertEqual(first.display_order, 0)
        self.assertTrue(first.is_top_skill)

        # Adding alias for an already-owned skill returns existing row without duplicate
        same = upsert_user_skill(self.user, 'Python3')
        self.assertEqual(same.id, first.id)
        self.assertEqual(UserSkill.objects.filter(user=self.user).count(), 1)

        # Fill up to MAX_USER_SKILLS (10)
        created_ids = [first.id]
        for idx in range(2, MAX_USER_SKILLS + 1):
            extra_skill = Skill.objects.create(name=f'Skill {idx}', category=SkillCategory.TECH, is_verified=True)
            row = upsert_user_skill(self.user, extra_skill.name)
            self.assertEqual(row.display_order, idx - 1)
            created_ids.append(row.id)

        overflow_skill = Skill.objects.create(name='Skill 11', category=SkillCategory.TECH, is_verified=True)
        with self.assertRaises(ValidationError):
            upsert_user_skill(self.user, overflow_skill.name)

        # Reorder reverses list -> positions 0..2 are automatically Top Skills
        reversed_ids = list(reversed(created_ids))
        reordered = reorder_user_skills(self.user, reversed_ids)
        self.assertEqual([r.id for r in reordered], reversed_ids)
        self.assertTrue(reordered[0].is_top_skill)
        self.assertTrue(reordered[2].is_top_skill)
        self.assertFalse(reordered[3].is_top_skill)

        # Partial or non-owned ID lists are rejected
        other_skill = upsert_user_skill(self.other_user, 'Python')
        with self.assertRaises(ValidationError):
            reorder_user_skills(self.user, reversed_ids[:-1] + [other_skill.id])

    def test_remove_user_skill_scopes_to_owner_and_recompacts_order(self):
        user_skill = upsert_user_skill(self.user, 'Python')
        second_skill = Skill.objects.create(name='Go', category=SkillCategory.TECH, is_verified=True)
        us2 = upsert_user_skill(self.user, second_skill.name)

        self.assertFalse(remove_user_skill(self.other_user, user_skill.id))
        self.assertTrue(UserSkill.objects.filter(id=user_skill.id).exists())

        self.assertTrue(remove_user_skill(self.user, user_skill.id))
        self.assertFalse(UserSkill.objects.filter(id=user_skill.id).exists())
        us2.refresh_from_db()
        self.assertEqual(us2.display_order, 0)

    def test_seed_skills_command_is_idempotent(self):
        call_command('seed_skills')
        first_count = Skill.objects.count()
        first_alias_count = SkillAlias.objects.count()
        self.assertGreaterEqual(first_count, 30)

        call_command('seed_skills')
        self.assertEqual(Skill.objects.count(), first_count)
        self.assertEqual(SkillAlias.objects.count(), first_alias_count)


class TalentsViewsTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='tirta.ui')
        self.other_user = User.objects.create_user(username='budi.ui')
        UserProfile.objects.create(
            user=self.user,
            account_role=AccountRole.USER,
            display_name='Tirta UI',
            slug='tirta.ui',
        )
        UserProfile.objects.create(
            user=self.other_user,
            account_role=AccountRole.USER,
            display_name='Budi UI',
            slug='budi.ui',
            faculty='Fakultas Ekonomi & Bisnis',
            study_program='Manajemen',
        )
        self.skill = Skill.objects.create(name='Django', category=SkillCategory.TECH, is_verified=True)
        SkillAlias.objects.create(alias_name='DRF-Alt', skill=self.skill)

    def test_anonymous_redirects_to_login_on_edit_and_serves_community_with_people_404(self):
        response = self.client.get(reverse('talents:profile_edit'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response['Location'])

        self.assertEqual(self.client.get('/people/').status_code, 404)
        self.assertEqual(reverse('community'), '/community/')

        community_res = self.client.get(reverse('community'))
        self.assertEqual(community_res.status_code, 200)
        self.assertContains(community_res, 'Komunitas')
        self.assertContains(community_res, 'Budi UI')
        self.assertContains(community_res, '@budi.ui')
        self.assertContains(community_res, 'Kunjungi')
        self.assertNotContains(community_res, 'jam/mgg')
        self.assertNotContains(community_res, 'Lihat Portofolio')
        self.assertNotContains(community_res, 'Terapkan Filter')

    def test_mandatory_profile_edit_locks_display_name_saves_contact_email_and_avatar(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'tirta.custom',
                'display_name': 'Nama Palsu',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'contact_email': 'tirta.kontak@ui.ac.id',
                'weekly_available_hours': 18,
                'availability_notes': 'Banyak waktu di hari Selasa dan Kamis sore',
                'avatar_mode': AvatarMode.ILLUSTRATION,
                'avatar_style': 'lorelei',
                'avatar_seed': 'tirta-seed',
            },
        )
        self.assertRedirects(response, reverse('talents:profile_edit'))
        profile = UserProfile.objects.get(user=self.user)
        self.assertTrue(profile.is_profile_complete)
        self.assertEqual(profile.display_name, 'Tirta UI')
        self.assertEqual(profile.slug, 'tirta.custom')
        self.assertEqual(profile.contact_email, 'tirta.kontak@ui.ac.id')
        self.assertEqual(profile.faculty, 'Fakultas Ilmu Komputer')
        self.assertEqual(profile.study_program, 'Ilmu Komputer')
        self.assertEqual(profile.weekly_available_hours, 18)
        self.assertEqual(profile.availability_notes, 'Banyak waktu di hari Selasa dan Kamis sore')
        self.assertEqual(profile.avatar_style, 'lorelei')
        self.assertIn('lorelei/svg?seed=tirta-seed', profile.avatar_url)

        # contact_email must NEVER leak on public /community/
        comm_html = self.client.get(reverse('community')).content.decode('utf-8')
        self.assertNotIn('tirta.kontak@ui.ac.id', comm_html)

    def test_avatar_upload_compresses_1_to_1_webp_and_cleans_up_on_switch(self):
        with tempfile.TemporaryDirectory() as tmp_media:
            with override_settings(MEDIA_ROOT=tmp_media):
                self.client.force_login(self.user)
                buf = io.BytesIO()
                Image.new('RGB', (800, 500), color=(250, 204, 21)).save(buf, format='JPEG')
                upload = SimpleUploadedFile('me.jpg', buf.getvalue(), content_type='image/jpeg')

                res = self.client.post(
                    reverse('talents:profile_edit'),
                    {
                        'slug': 'tirta.ui',
                        'faculty': 'Fakultas Ilmu Komputer',
                        'study_program': 'Ilmu Komputer',
                        'contact_email': 'tirta@ui.ac.id',
                        'weekly_available_hours': 12,
                        'avatar_mode': AvatarMode.UPLOAD,
                        'avatar_image': upload,
                    },
                )
                self.assertRedirects(res, reverse('talents:profile_edit'))
                profile = UserProfile.objects.get(user=self.user)
                self.assertEqual(profile.avatar_mode, AvatarMode.UPLOAD)
                self.assertTrue(profile.avatar_image.name.startswith('avatars/'))
                self.assertTrue(profile.avatar_image.name.endswith('.webp'))
                stored_name = profile.avatar_image.name
                self.assertTrue(profile.avatar_image.storage.exists(stored_name))

                # Switch back to illustration -> deletes old uploaded object
                res2 = self.client.post(
                    reverse('talents:profile_edit'),
                    {
                        'slug': 'tirta.ui',
                        'faculty': 'Fakultas Ilmu Komputer',
                        'study_program': 'Ilmu Komputer',
                        'contact_email': 'tirta@ui.ac.id',
                        'weekly_available_hours': 12,
                        'avatar_mode': AvatarMode.ILLUSTRATION,
                        'avatar_style': 'notionists',
                        'avatar_seed': 'tirta',
                    },
                )
                self.assertRedirects(res2, reverse('talents:profile_edit'))
                profile.refresh_from_db()
                self.assertEqual(profile.avatar_mode, AvatarMode.ILLUSTRATION)
                self.assertFalse(profile.avatar_image)
                self.assertFalse(profile.avatar_image.storage.exists(stored_name))

    def test_mandatory_profile_rejects_non_cc0_avatar_and_invalid_or_duplicate_username(self):
        self.client.force_login(self.user)
        bad_avatar = self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'tirta.ui',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'contact_email': 'tirta@ui.ac.id',
                'weekly_available_hours': 12,
                'avatar_style': 'avataaars',
            },
        )
        self.assertEqual(bad_avatar.status_code, 400)
        self.assertTrue(bad_avatar.context['profile_form'].errors.get('avatar_style'))

        for bad_slug in ('', 'budi.ui', 'BUDI.UI', 'community', 'recruitments'):
            res = self.client.post(
                reverse('talents:profile_edit'),
                {
                    'slug': bad_slug,
                    'faculty': 'Fakultas Ilmu Komputer',
                    'study_program': 'Ilmu Komputer',
                    'contact_email': 'tirta@ui.ac.id',
                    'weekly_available_hours': 12,
                    'avatar_style': 'notionists',
                },
            )
            self.assertEqual(res.status_code, 400)
            self.assertTrue(res.context['profile_form'].errors.get('slug'))

    def test_username_check_htmx_endpoint_returns_live_status(self):
        self.client.force_login(self.user)
        current = self.client.get(reverse('talents:username_check'), {'slug': 'tirta.ui'})
        self.assertContains(current, 'Username aktifmu saat ini')

        taken = self.client.get(reverse('talents:username_check'), {'slug': 'budi.ui'})
        self.assertContains(taken, 'sudah digunakan')

        reserved = self.client.get(reverse('talents:username_check'), {'slug': 'community'})
        self.assertContains(reserved, 'dicadangkan')

        available = self.client.get(reverse('talents:username_check'), {'slug': 'tirta.baru'})
        self.assertContains(available, 'Username tersedia')

    def test_htmx_curated_skill_add_reorder_and_owner_scoped_delete(self):
        for profile in (self.user.profile, self.other_user.profile):
            profile.faculty = profile.faculty or 'Fakultas Ilmu Komputer'
            profile.study_program = profile.study_program or 'Ilmu Komputer'
            profile.contact_email = profile.contact_email or f'{profile.slug}@ui.ac.id'
            profile.save(update_fields=['faculty', 'study_program', 'contact_email'])

        self.client.force_login(self.user)

        autocomplete = self.client.get(reverse('talents:skill_search'), {'skill_name': 'Dja'})
        self.assertEqual(autocomplete.status_code, 200)
        self.assertContains(autocomplete, 'Django')

        # Custom skill auto-creates unverified Skill and attaches to user
        custom_res = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': 'SvelteKit Custom'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(custom_res.status_code, 200)
        self.assertContains(custom_res, 'SvelteKit Custom')
        custom_skill = Skill.objects.get(name='SvelteKit Custom')
        self.assertFalse(custom_skill.is_verified)
        UserSkill.objects.filter(user=self.user, skill=custom_skill).delete()

        add_res = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': 'DRF-Alt'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertContains(add_res, 'Django')
        self.assertNotContains(add_res, 'Level (1-5)')
        self.assertNotContains(add_res, 'Tautan Bukti')
        user_skill = UserSkill.objects.get(user=self.user, skill=self.skill)
        self.assertEqual(user_skill.display_order, 0)
        self.assertTrue(user_skill.is_top_skill)

        skill2 = Skill.objects.create(name='PostgreSQL', category=SkillCategory.TECH, is_verified=True)
        add_res2 = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': skill2.name},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(add_res2.status_code, 200)
        user_skill2 = UserSkill.objects.get(user=self.user, skill=skill2)
        self.assertEqual(user_skill2.display_order, 1)

        # Up/Down move button + drag-and-drop ordered_ids reorder
        move_res = self.client.post(
            reverse('talents:skill_reorder'),
            {'move_id': user_skill2.id, 'direction': 'up'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(move_res.status_code, 200)
        user_skill.refresh_from_db()
        user_skill2.refresh_from_db()
        self.assertEqual(user_skill2.display_order, 0)
        self.assertEqual(user_skill.display_order, 1)

        drag_res = self.client.post(
            reverse('talents:skill_reorder'),
            {'ordered_ids': f'{user_skill.id},{user_skill2.id}'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(drag_res.status_code, 200)
        user_skill.refresh_from_db()
        user_skill2.refresh_from_db()
        self.assertEqual(user_skill.display_order, 0)
        self.assertEqual(user_skill2.display_order, 1)

        # Other user cannot delete Tirta's skill
        self.client.force_login(self.other_user)
        forbidden_del = self.client.post(
            reverse('talents:skill_delete', args=[user_skill.id]),
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(forbidden_del.status_code, 404)

        # Owner deletes skill via HTMX
        self.client.force_login(self.user)
        del_res = self.client.post(
            reverse('talents:skill_delete', args=[user_skill.id]),
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(del_res.status_code, 200)
        self.assertFalse(UserSkill.objects.filter(id=user_skill.id).exists())
        user_skill2.refresh_from_db()
        self.assertEqual(user_skill2.display_order, 0)

    def test_community_directory_excludes_admins_taken_down_and_supports_seeded_pagination(self):
        User = get_user_model()
        admin_user = User.objects.create_user(username='admin.dir', email='admindir@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(
            user=admin_user,
            account_role=AccountRole.ADMIN,
            display_name='Admin Hidden',
        )
        UserProfile.objects.filter(user=self.other_user).update(is_portfolio_taken_down=True)

        comm_res = self.client.get(reverse('community'))
        self.assertEqual(comm_res.status_code, 200)
        self.assertContains(comm_res, 'Tirta UI')
        self.assertNotContains(comm_res, 'Admin Hidden')
        self.assertNotContains(comm_res, 'Budi UI')

        # Re-enable Budi + create 10 extra members (12 total) to verify seeded pagination
        UserProfile.objects.filter(user=self.other_user).update(is_portfolio_taken_down=False)
        upsert_user_skill(self.other_user, 'Django')
        for idx in range(1, 11):
            extra = User.objects.create_user(username=f'member{idx}.ui')
            UserProfile.objects.create(
                user=extra,
                account_role=AccountRole.USER,
                display_name=f'Member {idx:02d}',
                slug=f'member.{idx:02d}',
                faculty='Fakultas Teknik',
            )

        page1 = self.client.get(reverse('community'), {'seed': 'seed2026', 'page': 1})
        page2 = self.client.get(reverse('community'), {'seed': 'seed2026', 'page': 2})
        p1_slugs = [c['profile'].slug for c in page1.context['community_cards']]
        p2_slugs = [c['profile'].slug for c in page2.context['community_cards']]
        self.assertEqual(len(p1_slugs), 10)
        self.assertEqual(len(p2_slugs), 2)
        self.assertEqual(len(set(p1_slugs) | set(p2_slugs)), 12)

        # HTMX search + refresh shuffle
        htmx_search = self.client.get(
            reverse('community'),
            {'q': 'Django', 'seed': 'seed2026'},
            HTTP_HX_REQUEST='true',
        )
        self.assertTemplateUsed(htmx_search, 'talents/partials/community_results.html')
        self.assertContains(htmx_search, 'Budi UI')
        self.assertNotContains(htmx_search, 'Member 01')

        shuffled = self.client.get(
            reverse('community'),
            {'seed': 'seed2026', 'shuffle': '1'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(shuffled.status_code, 200)
        self.assertNotEqual(shuffled.context['seed'], 'seed2026')
        self.assertIn('seed=', shuffled['HX-Push-Url'])
        self.assertNotIn('shuffle=1', shuffled['HX-Push-Url'])

    def test_talents_and_community_templates_respect_ui_guards(self):
        community_html = self.client.get(reverse('community')).content.decode('utf-8')
        self.client.force_login(self.user)
        edit_html = self.client.get(reverse('talents:profile_edit')).content.decode('utf-8')

        self.assertIn('Pilih Avatar', edit_html)
        self.assertIn('Nama Lengkap', edit_html)
        self.assertNotIn('SSO UI', edit_html)
        self.assertNotIn('SSO UI', community_html)
        self.assertIn('Catatan Jam Luang', edit_html)
        self.assertNotIn('Terpakai', edit_html)
        self.assertNotIn('type="text" name="avatar_seed"', edit_html)

        for html in (community_html, edit_html):
            for forbidden in ('from-purple-', 'to-pink-', 'z-[9999]', '✨', 'text-[', '—'):
                self.assertNotIn(forbidden, html)
            self.assertIn('min-h-11', html)
            self.assertIn('cursor-pointer', html)

    def test_zero_weekly_hours_preserved_and_prodi_map_uses_json_script(self):
        profile = self.user.profile
        profile.weekly_available_hours = 0
        profile.save(update_fields=['weekly_available_hours'])
        self.client.force_login(self.user)
        res = self.client.get(reverse('talents:profile_edit'))
        self.assertEqual(res.status_code, 200)
        html = res.content.decode('utf-8')
        self.assertIn('name="weekly_available_hours"', html)
        self.assertIn('value="0"', html)
        self.assertIn('id="prodi-map-data"', html)
        self.assertNotIn('prodiMap: {', html)

    def test_incomplete_profile_blocked_from_skill_mutations_with_htmx_and_redirect(self):
        self.client.force_login(self.user)
        std_res = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': 'Django'},
        )
        self.assertRedirects(std_res, reverse('talents:profile_edit'), fetch_redirect_response=False)
        self.assertEqual(UserSkill.objects.filter(user=self.user).count(), 0)

        hx_res = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': 'Django'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(hx_res.status_code, 200)
        self.assertEqual(hx_res['HX-Redirect'], reverse('talents:profile_edit'))
        self.assertEqual(UserSkill.objects.filter(user=self.user).count(), 0)

    def test_profile_edit_renders_uncategorized_avatar_picker_and_gates_portfolio_cta(self):
        self.client.force_login(self.user)
        incomplete_res = self.client.get(reverse('talents:profile_edit'))
        self.assertEqual(incomplete_res.status_code, 200)
        incomplete_html = incomplete_res.content.decode('utf-8')

        self.assertIn('id="avatar-presets-data"', incomplete_html)
        self.assertNotIn('id="avatar-groups-data"', incomplete_html)
        self.assertNotIn('Semua Gaya', incomplete_html)
        self.assertIn('markAvatarFailed', incomplete_html)
        self.assertIn('visibleAvatarPresets', incomplete_html)
        self.assertIn("avatarModalOpen && avatarTab === 'illustration'", incomplete_html)
        self.assertNotIn('Lengkapi profilmu supaya kamu bisa melamar atau membuka rekrutmen.', incomplete_html)
        self.assertNotIn('Kelola Portofolio', incomplete_html)

        match = re.search(
            r'<script id="avatar-presets-data" type="application/json">(.*?)</script>',
            incomplete_html,
            re.DOTALL,
        )
        self.assertIsNotNone(match)
        presets = json.loads(match.group(1))
        self.assertEqual(len(presets), 24)
        self.assertEqual(len({item['url'] for item in presets}), 24)

        profile = self.user.profile
        profile.faculty = 'Fakultas Ilmu Komputer'
        profile.study_program = 'Ilmu Komputer'
        profile.contact_email = 'tirta@ui.ac.id'
        profile.save(update_fields=['faculty', 'study_program', 'contact_email'])

        complete_html = self.client.get(reverse('talents:profile_edit')).content.decode('utf-8')
        self.assertIn('Kelola Portofolio', complete_html)

    def test_missing_profile_user_saving_mandatory_profile_backfills_display_name_and_unlocks_dashboard(self):
        User = get_user_model()
        orphan = User.objects.create_user(
            username='orphan.ui',
            email='orphan.ui@ui.ac.id',
            first_name='Orphan',
            last_name='Student',
        )
        self.client.force_login(orphan)

        get_html = self.client.get(reverse('talents:profile_edit')).content.decode('utf-8')
        self.assertIn('aria-describedby="lock-tip-portfolio"', get_html)
        self.assertIn('id="lock-tip-portfolio"', get_html)
        self.assertIn('x-ref="warningCloseBtn"', get_html)
        self.assertIn('@focus="lockedMenuNotice =', get_html)

        post_res = self.client.post(
            reverse('talents:profile_edit'),
            {
                'slug': 'orphan.ui',
                'contact_email': 'orphan.ui@ui.ac.id',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'weekly_available_hours': 8,
                'avatar_mode': 'ILLUSTRATION',
                'avatar_style': 'notionists',
            },
        )
        self.assertRedirects(post_res, reverse('talents:profile_edit'))
        orphan.refresh_from_db()
        self.assertEqual(orphan.profile.display_name, 'Orphan Student')
        self.assertTrue(orphan.profile.is_profile_complete)
        self.assertEqual(self.client.get(reverse('portfolio:editor')).status_code, 200)
