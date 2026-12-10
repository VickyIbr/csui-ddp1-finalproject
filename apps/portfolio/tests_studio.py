from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase

from apps.accounts.models import UserProfile
from apps.execution.models import PeerReview
from apps.portfolio.models import PortfolioMode, PortfolioProject
from apps.portfolio.sanitizer import PortfolioValidationError
from apps.portfolio.services import (
    PROJECT_DATA_SCHEMA,
    get_visible_portfolio_projects,
    render_custom_portfolio_document,
    reset_portfolio_studio,
    save_portfolio_studio,
    serialize_projects_for_custom_template,
)
from apps.projects.models import Project, ProjectState


class PortfolioStudioServiceTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create_user(username='nadia.ui')
        self.profile = UserProfile.objects.create(
            user=self.user,
            display_name='Nadia',
            contact_email='secret.nadia@ui.ac.id',
            slug='nadia',
            bio='Private bio',
        )
        self.reviewer_no_slug = User.objects.create_user(username='tanpa.slug')
        UserProfile.objects.create(user=self.reviewer_no_slug, display_name='Rekan Tanpa Slug', slug=None)

        self.source_project = Project.objects.create(
            initiator=self.user,
            title='Kampus Hijau',
            problem_statement='Masalah sampah',
            target_output='Aplikasi peta',
            state=ProjectState.COMPLETED,
        )
        self.visible_item = PortfolioProject.objects.create(
            user=self.user,
            source_project=self.source_project,
            title='Kampus Hijau',
            description='Aplikasi peta.',
            role_title='Backend',
            project_url='https://github.com/nadia/hijau',
            display_order=0,
            is_visible=True,
        )
        self.hidden_item = PortfolioProject.objects.create(
            user=self.user,
            title='Proyek Rahasia',
            description='Jangan tampil',
            display_order=1,
            is_visible=False,
            hide_from_showcase=True,
        )
        PeerReview.objects.create(
            project=self.source_project,
            reviewer=self.reviewer_no_slug,
            reviewee=self.user,
            comment='Kolaborasi rapi',
            is_revealed=True,
        )

    def test_serializer_reuses_visible_order_excludes_hidden_and_exposes_no_profile_data(self):
        rf = RequestFactory()
        req = rf.get('/portfolio/edit/studio/')
        visible = get_visible_portfolio_projects(self.user)
        self.assertEqual([p.id for p in visible], [self.visible_item.id])

        serialized = serialize_projects_for_custom_template(self.user, request=req)
        self.assertEqual(len(serialized), 1)
        item = serialized[0]
        self.assertEqual(item['title'], 'Kampus Hijau')
        self.assertTrue(item['is_verified'])
        self.assertEqual(item['url_label'], 'Lihat Repository')
        self.assertEqual(item['reviews'][0]['reviewer_name'], 'Rekan Tanpa Slug')
        self.assertEqual(item['reviews'][0]['reviewer_url'], '')
        self.assertNotIn('secret.nadia@ui.ac.id', str(serialized))
        self.assertNotIn('Private bio', str(serialized))
        self.assertTrue(any(f['name'] == 'projects[].title' for f in PROJECT_DATA_SCHEMA))

    def test_save_studio_validates_syntax_and_reset_restores_starter(self):
        with self.assertRaises(PortfolioValidationError):
            save_portfolio_studio(
                self.user,
                raw_html='{% if projects %}broken',
                raw_css='',
                mode=PortfolioMode.CUSTOM_HTML,
            )

        page = save_portfolio_studio(
            self.user,
            raw_html='{% for project in projects %}<h2>{{ project.title }}</h2>{% endfor %}',
            raw_css='h2 { color: #111827; }',
            mode=PortfolioMode.CUSTOM_HTML,
        )
        self.assertEqual(page.mode, PortfolioMode.CUSTOM_HTML)
        self.assertIn('color: #111827;', page.raw_css)

        reset_page = reset_portfolio_studio(self.user, switch_to_builtin=True)
        self.assertEqual(reset_page.mode, PortfolioMode.PROFILE_CARD)
        self.assertIn('{% for project in projects %}', reset_page.raw_html)

    def test_render_custom_portfolio_document_returns_errors_without_raising(self):
        srcdoc, errors = render_custom_portfolio_document('{% unknown %}', '', [])
        self.assertEqual(srcdoc, '')
        self.assertEqual(len(errors), 1)
