import unittest,tempfile,pathlib,json,base64
from build_pages import build,public_key,origin,PUBLIC_FILES
class PagesTest(unittest.TestCase):
    def env(self):
        return {"TMF_API_BASE":"https://example.org","TMF_SUPABASE_URL":"https://test.supabase.co","TMF_SUPABASE_PUBLIC_KEY":"sb_publishable_TEST_ONLY_123456"}
    def test_public_artifact_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"site";build(p,self.env())
            self.assertEqual(set(x.name for x in p.iterdir()),set(PUBLIC_FILES)|{"config.js",".nojekyll"})
            content=(p/"index.html").read_text();self.assertIn('Content-Security-Policy',content);self.assertIn("https://test.supabase.co",content);self.assertNotIn("frame-ancestors",content)
    def test_missing_secret_and_existing_output_refused(self):
        with tempfile.TemporaryDirectory() as d:
            p=pathlib.Path(d)/"site"
            for key in ["","sb_secret_FAKE_TEST","service_role_secret"]:
                with self.assertRaises(ValueError):build(p,{**self.env(),"TMF_SUPABASE_PUBLIC_KEY":key})
            self.assertFalse(p.exists())
            p.mkdir()
            with self.assertRaises(ValueError):build(p,self.env())
    def test_legacy_anon_only(self):
        p=lambda role: "x."+base64.urlsafe_b64encode(json.dumps({"role":role}).encode()).decode().rstrip("=")+".x"
        self.assertEqual(public_key(p("anon")),p("anon"))
        with self.assertRaises(ValueError):public_key(p("service_role"))
    def test_https_origin_only(self):
        for value in ["http://example.org","https://example.org/a","https://u:p@example.org","https://example.org?x=y"]:
            with self.assertRaises(ValueError):origin(value)
