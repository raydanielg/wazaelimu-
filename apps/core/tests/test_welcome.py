from django.test import SimpleTestCase, override_settings


class WelcomePageTests(SimpleTestCase):
    @override_settings(DEBUG=False)
    def test_root_shows_branded_welcome_page_when_debug_is_disabled(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Backend is working successfully!")
        self.assertContains(response, "The production backend is running with DEBUG=False.")
        self.assertNotContains(response, "DEBUG=True is enabled in development.")
