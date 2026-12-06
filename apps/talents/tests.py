from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from apps.accounts.models import AccountRole, UserProfile
from apps.talents.models import Skill, SkillAlias, SkillCategory, UserSkill
from apps.talents.services import (
    remove_user_skill,
    resolve_curated_skill,
    search_skills,
    toggle_top_skill,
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

    def test_resolve_curated_skill_accepts_catalog_and_rejects_unlisted(self):
        resolved_alias = resolve_curated_skill('  py  ')
        self.assertEqual(resolved_alias.id, self.python_skill.id)

        resolved_name = resolve_curated_skill('PYTHON')
        self.assertEqual(resolved_name.id, self.python_skill.id)

        with self.assertRaises(ValidationError):
            resolve_curated_skill('Unlisted Magic Skill')

        results = list(search_skills('py'))
        self.assertIn(self.python_skill, results)

    def test_upsert_user_skill_and_top_skill_toggle(self):
        user_skill = upsert_user_skill(
            self.user,
            'Py',
            proficiency=4,
            proof_url='https://github.com/tirta',
            is_top_skill=True,
        )
        self.assertEqual(user_skill.skill_id, self.python_skill.id)
        self.assertEqual(user_skill.proficiency, 4)
        self.assertTrue(user_skill.is_top_skill)

        toggled = toggle_top_skill(self.user, user_skill.id)
        self.assertFalse(toggled.is_top_skill)

        updated = upsert_user_skill(
            self.user,
            'Python3',
            proficiency=5,
            proof_url='https://github.com/tirta/repo',
            is_top_skill=False,
        )
        self.assertEqual(updated.id, user_skill.id)
        self.assertEqual(updated.proficiency, 5)
        self.assertEqual(UserSkill.objects.filter(user=self.user).count(), 1)

        with self.assertRaises(ValidationError):
            upsert_user_skill(self.user, 'Python', proficiency=6)

        with self.assertRaises(ValidationError):
            upsert_user_skill(self.user, 'Python', proficiency=3, proof_url='javascript:alert(1)')

    def test_remove_user_skill_scopes_to_owner(self):
        user_skill = upsert_user_skill(self.user, 'Python', proficiency=4)
        self.assertFalse(remove_user_skill(self.other_user, user_skill.id))
        self.assertTrue(UserSkill.objects.filter(id=user_skill.id).exists())

        self.assertTrue(remove_user_skill(self.user, user_skill.id))
        self.assertFalse(UserSkill.objects.filter(id=user_skill.id).exists())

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

    def test_anonymous_redirects_to_login_on_edit_but_allows_people_directory(self):
        response = self.client.get(reverse('talents:profile_edit'))
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response['Location'])

        people_res = self.client.get(reverse('people'))
        self.assertEqual(people_res.status_code, 200)
        self.assertContains(people_res, 'Budi UI')
        self.assertContains(people_res, '@budi.ui')

    def test_mandatory_profile_edit_saves_faculty_prodi_hours_and_cc0_avatar(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('talents:profile_edit'),
            {
                'display_name': 'Tirta Pratama',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'weekly_available_hours': 18,
                'busy_notes': 'Kosong sore hari',
                'avatar_style': 'lorelei',
                'avatar_seed': 'tirta-seed',
            },
        )
        self.assertRedirects(response, reverse('talents:profile_edit'))
        profile = UserProfile.objects.get(user=self.user)
        self.assertTrue(profile.is_profile_complete)
        self.assertEqual(profile.faculty, 'Fakultas Ilmu Komputer')
        self.assertEqual(profile.study_program, 'Ilmu Komputer')
        self.assertEqual(profile.weekly_available_hours, 18)
        self.assertEqual(profile.avatar_style, 'lorelei')
        self.assertIn('lorelei/svg?seed=tirta-seed', profile.avatar_url)

    def test_mandatory_profile_edit_rejects_non_cc0_avatar_style(self):
        self.client.force_login(self.user)
        response = self.client.post(
            reverse('talents:profile_edit'),
            {
                'display_name': 'Tirta Pratama',
                'faculty': 'Fakultas Ilmu Komputer',
                'study_program': 'Ilmu Komputer',
                'weekly_available_hours': 12,
                'avatar_style': 'avataaars',
            },
        )
        self.assertEqual(response.status_code, 400)
        self.assertTrue(response.context['profile_form'].errors.get('avatar_style'))

    def test_htmx_curated_skill_add_toggle_and_owner_scoped_delete(self):
        self.client.force_login(self.user)

        autocomplete = self.client.get(reverse('talents:skill_search'), {'skill_name': 'Dja'})
        self.assertEqual(autocomplete.status_code, 200)
        self.assertContains(autocomplete, 'Django')

        # Unlisted skill must be rejected
        bad_res = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': 'Unknown Skill X', 'proficiency': 4},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(bad_res.status_code, 200)
        self.assertContains(bad_res, 'katalog resmi')

        add_res = self.client.post(
            reverse('talents:skill_add'),
            {'skill_name': 'DRF-Alt', 'proficiency': 4, 'proof_url': 'https://github.com/tirta/p1', 'is_top_skill': 'on'},
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(add_res.status_code, 200)
        self.assertContains(add_res, 'Django')
        user_skill = UserSkill.objects.get(user=self.user, skill=self.skill)
        self.assertTrue(user_skill.is_top_skill)

        toggle_res = self.client.post(
            reverse('talents:skill_toggle_top', args=[user_skill.id]),
            HTTP_HX_REQUEST='true',
        )
        self.assertEqual(toggle_res.status_code, 200)
        user_skill.refresh_from_db()
        self.assertFalse(user_skill.is_top_skill)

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

    def test_people_directory_excludes_admins_and_taken_down_portfolios(self):
        User = get_user_model()
        admin_user = User.objects.create_user(username='admin.dir', email='admindir@ui.ac.id', password='x', is_staff=True)
        UserProfile.objects.create(
            user=admin_user,
            account_role=AccountRole.ADMIN,
            display_name='Admin Hidden',
        )
        UserProfile.objects.filter(user=self.other_user).update(is_portfolio_taken_down=True)

        people_res = self.client.get(reverse('people'))
        self.assertEqual(people_res.status_code, 200)
        self.assertContains(people_res, 'Tirta UI')
        self.assertNotContains(people_res, 'Admin Hidden')
        self.assertNotContains(people_res, 'Budi UI')

    def test_talents_and_people_templates_respect_ui_guards(self):
        people_html = self.client.get(reverse('people')).content.decode('utf-8')
        self.client.force_login(self.user)
        edit_html = self.client.get(reverse('talents:profile_edit')).content.decode('utf-8')

        for html in (people_html, edit_html):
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
