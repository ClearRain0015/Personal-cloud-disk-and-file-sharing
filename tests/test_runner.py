import json
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.templatetags.static import static
from django.test import SimpleTestCase, TestCase
from django.urls import reverse


class RunnerPageTests(TestCase):
    def test_guest_must_log_in(self):
        url = reverse("game:play")
        self.assertRedirects(self.client.get(url), f"{reverse('accounts:login')}?next={url}")

    def test_member_can_open_runner_from_drive_and_return(self):
        self.client.force_login(get_user_model().objects.create_user("runner-player"))
        drive_url = reverse("drive:index")
        lobby_url = reverse("game:index")
        url = reverse("game:play")
        self.assertContains(self.client.get(drive_url), f'href="{lobby_url}"')
        self.assertContains(self.client.get(lobby_url), f'href="{url}"')
        response = self.client.get(url)
        self.assertTemplateUsed(response, "game/runner.html")
        self.assertContains(response, f'href="{lobby_url}"')
        self.assertContains(response, f'src="{static("game/runner/src/main.js")}?v=4"')
        self.assertContains(response, 'id="play-btn"')
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.assertIn("default-src 'self'", response.headers["Content-Security-Policy"])
        self.assertNotIn("unsafe-inline", response.headers["Content-Security-Policy"])
        self.assertEqual(self.client.post(url).status_code, 405)


class RunnerAssetTests(SimpleTestCase):
    def test_dependencies_are_available_to_collectstatic(self):
        for name in (
            "preview.css",
            "src/main.js",
            "vendor/three/three.module.js",
            "vendor/three/three.core.js",
            "vendor/three/addons/loaders/GLTFLoader.js",
            "vendor/three/addons/utils/BufferGeometryUtils.js",
            "vendor/three/addons/utils/SkeletonUtils.js",
            "assets/nailong-fan.glb",
        ):
            with self.subTest(asset=name):
                self.assertIsNotNone(finders.find(f"game/runner/{name}"))

    def test_runner_model_is_a_complete_glb(self):
        path = finders.find("game/runner/assets/nailong-fan.glb")
        self.assertIsNotNone(path)
        with Path(path).open("rb") as model:
            self.assertEqual(model.read(8), b"glTF\x02\x00\x00\x00")
            self.assertEqual(int.from_bytes(model.read(4), "little"), Path(path).stat().st_size)
            json_length = int.from_bytes(model.read(4), "little")
            self.assertEqual(model.read(4), b"JSON")
            gltf = json.loads(model.read(json_length))
            self.assertEqual({clip["name"] for clip in gltf["animations"]}, {"Idle", "Run", "Jump", "Duck"})
