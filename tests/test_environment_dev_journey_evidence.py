import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/environments"))
import dev_journey_evidence as verifier
from test_dev_stack import FakeCloud, fixture_manifest
from test_environment_dev_workshop_evidence import FixtureAPI, NOW, PRODUCER


def manifest():
    raw = json.dumps(fixture_manifest()).replace("fixture-jems-dev", "jems-jzw-dev").replace(
        "1234567890123", "300049441641").replace("us-east4", "us-east5")
    return json.loads(raw)


class TestSite:
    def __init__(self, source):
        self.session = "test-only"
        self.requests = []
        self.data = {
            "/jems-dev.json": {"version": 1, "environment": "development", "sourceSha": source, "adultsOnly": True,
                               "syntheticProfilesOnly": True, "experiences": ["child", "adult"],
                               "backendStatus": "check-authorized-readiness"},
            "/build-info.json": {"environment": "development", "dirty": False, "sha": source},
            "/factory-config.json": {"version": 1, "mode": "remote", "apiBaseUrl": verifier.ORIGIN,
                                     "previewOrigin": verifier.ORIGIN.replace("-app-", "-preview-")},
            "/": b'<link href="./assets/index-1.css"><script src="./assets/index-2.js"></script>',
            "/assets/index-1.css": b"html{}", "/assets/index-2.js": b"/* test */",
        }
        for capability, route in verifier.STATUS.items():
            self.data[route] = {"available": False, "reason": "ALLOWANCE_REQUIRED"} if capability == "generation" else {
                "available": False, "mode": "unavailable"}

    def get(self, path, *, anonymous=False):
        self.requests.append((path, anonymous))
        if anonymous:
            assert path == "/jems-dev.json"
            return None
        value = self.data[path]
        return value if isinstance(value, bytes) else json.dumps(value).encode()


class JourneyEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.manifest = manifest()
        self.cloud = FakeCloud(self.manifest)
        self.site = TestSite(self.manifest["sourceSha"])

    def collect(self, **kwargs):
        return verifier.collect(self.manifest, verifier.fingerprint(self.manifest), self.cloud, self.site,
                                clock=kwargs.pop("clock", lambda: NOW), **kwargs)

    def test_unavailable_readiness_and_unqualified_releases_stay_visible(self):
        report = self.collect()
        self.assertEqual(set(report["observedReleaseFields"]), {"sourceSha", "deploymentManifestSha256",
                         "householdConfigurationSha256", "allowanceExpiresAt"})
        self.assertEqual(set(report["unverifiedReleaseFields"]), {"frontendSha256", "sandboxSha256", "workerSha", "familyReleaseIdentitySha256"})
        self.assertIsNone(report["releaseIdentitySha256"])
        self.assertFalse(report["functionalAcceptanceVerified"] or report["authorizesMutation"])
        self.assertEqual(len({p["requirement"] for p in report["outstandingProofs"]}), 22)
        self.assertEqual(len(report["outstandingProofs"]), 41)
        items = [p for p in report["outstandingProofs"] if p["partialObservation"]]
        self.assertEqual([p["proof"] for p in items], ["current-readiness"])
        observation, = report["observations"]
        self.assertFalse(observation["allFourReportAvailable"])
        self.assertEqual(observation["statuses"]["generation"]["reason"], "ALLOWANCE_REQUIRED")
        self.assertEqual(set(verifier.NEEDS), verifier.audit.PROOFS)
        self.assertEqual([p for p, anon in self.site.requests if p.startswith("/v1/")], list(verifier.STATUS.values()))

    def test_premium_manifest_and_named_serving_revision_with_stale_ready_pointer(self):
        self.manifest["generationEnabled"] = True
        self.manifest["budget"]["maxJobMicroUsd"] = 1
        self.manifest["coachEnvironment"]["FACTORY_PREMIUM_BUILDER_APPROVED"] = "true"
        self.cloud = FakeCloud(self.manifest)
        for raw in self.cloud.services.values():
            raw["spec"]["traffic"] = copy.deepcopy(raw["status"]["traffic"])
            raw["status"]["latestReadyRevisionName"] = raw["metadata"]["name"] + "-stale"
        self.assertEqual(self.collect()["observedReleaseFields"]["sourceSha"], self.manifest["sourceSha"])
        with self.assertRaises(verifier.DevError):
            verifier.validate(self.manifest, release=True)
        app = self.cloud.services["jems-dev-app"]
        for row in ({"revisionName":"jems-dev-app-other","percent":100},
                    {**app["spec"]["traffic"][0],"tag":"old"},
                    {**app["spec"]["traffic"][0],"latestRevision":True},
                    {**app["spec"]["traffic"][0],"percent":50}):
            with self.subTest(row=row), patch.dict(app["spec"], {"traffic":[row]}), self.assertRaises(verifier.DevError):
                self.collect()
        with patch.dict(self.manifest["budget"],{"maxJobMicroUsd":2}), self.assertRaises(verifier.DevError):
            self.collect()

    def test_android_run_attaches_only_observed_android_steps(self):
        from test_environment_dev_android_evidence import AndroidAPI
        api=AndroidAPI()
        self.site.session=None
        entry=verifier.entry_identity(self.site,self.manifest["sourceSha"])
        api.data.update(sourceSha=self.manifest["sourceSha"],beforeSha256=entry,afterSha256=entry)
        api.archive("android-workshop.json")
        result=self.collect(android_run=11,android_producer=api.producer,android_actions=api)
        self.assertEqual([(row["requirement"],row["proof"]) for row in result["observations"]],
                         [("navigation-and-safe-exits","physical-android-tablet"),("original-art-drafts-and-keep","physical-android-tablet")])
        self.assertEqual(len(result["outstandingProofs"]),41)
        self.assertFalse(result["functionalAcceptanceVerified"])
        self.assertFalse(result["authorizesMutation"])

    def test_existing_workshop_producer_only_covers_its_observed_steps(self):
        self.site.session = None
        api = FixtureAPI()
        current = verifier.entry_identity(self.site, self.manifest["sourceSha"])
        api.data.update(sourceSha=self.manifest["sourceSha"], beforeSha256=current, afterSha256=current)
        api.archive()
        report = self.collect(workshop_run=11, actions=api, producer=PRODUCER)
        self.assertEqual(len(report["observations"]), 2)
        self.assertEqual(report["observations"][0]["steps"] + report["observations"][1]["steps"], verifier.workshop.STEPS)
        self.assertEqual({x["proof"] for x in report["observations"]}, {"deployed-ui"})
        self.assertTrue(all(x["receipt"]["artifactId"] == 22 for x in report["observations"]))
        self.assertFalse(any(p.startswith("/v1/") for p, _ in self.site.requests))
        self.assertEqual(len(report["outstandingProofs"]), 41)
        for forged in ({"runId": 11, "proof": "observed-coaching-quality"}, True, "11"):
            with self.subTest(forged=forged), self.assertRaises(ValueError):
                self.collect(workshop_run=forged, actions=api, producer=PRODUCER)
        api.data["scope"] = "physical-ipad-safari"
        api.archive()
        with self.assertRaises(ValueError):
            self.collect(workshop_run=11, actions=api, producer=PRODUCER)

    def test_scope_fixture_mode_wrong_route_and_conflicting_readiness_rejected(self):
        tests = [
            ("conversation", {"available": True, "mode": "fixture"}), ("narration", {"available": True, "mode": "private"}),
            ("dictation", {"available": 1, "mode": "private"}), ("generation", {"available": False, "reason": "READY"}),
            ("generation", {"available": True, "reason": "READY", "modelPolicy": {"configuredVersion": "legacy",
             "activeVersion": None}}), ("conversation", {"available": True, "mode": "model"}),
            ("narration", {"available": False, "mode": "unavailable", "result": "success"})]
        for capability, row in tests:
            self.site = TestSite(self.manifest["sourceSha"])
            self.site.data[verifier.STATUS[capability]] = row
            with self.subTest(capability=capability, row=row), self.assertRaises(ValueError):
                self.collect()

    def test_each_available_endpoint_has_its_own_wire_contract_and_live_allowance(self):
        routes = verifier.STATUS
        site = self.site
        for kind, mode in (("conversation", "model"), ("dictation", "private"), ("narration", "natural")):
            site.data[routes[kind]] = {"available": True, "mode": mode}
        site.data[routes["generation"]] = {"available": True, "reason": "READY"}
        self.manifest["generationEnabled"] = True
        self.manifest["coachEnvironment"].update({flag: "true" for flag in (
            "FACTORY_COACH_APPROVED", "FACTORY_COACH_AUDIO_APPROVED", "FACTORY_NARRATION_APPROVED")})
        self.cloud = FakeCloud(self.manifest)
        self.assertTrue(self.collect()["observations"][0]["allFourReportAvailable"])
        site.data[routes["dictation"]] = {"available": False, "mode": "unavailable"}
        self.assertFalse(self.collect()["observations"][0]["allFourReportAvailable"])
        with self.assertRaises(ValueError):
            self.collect(clock=lambda: self.manifest["budget"]["expiresAt"])

    def test_pinned_actions_transport_only_reads_the_expected_run_and_caps_the_archive(self):
        actions = verifier.WorkshopActions(PRODUCER, 11)
        root = "repos/" + PRODUCER.repository + "/actions/"
        with patch.object(verifier, "github_json", return_value={"jobs": []}) as read:
            self.assertEqual(actions.pages(root+"runs/11/attempts/1/jobs", "jobs"), [])
            read.assert_called_once_with(root+"runs/11/attempts/1/jobs?per_page=100&page=1", 2*1024*1024)
            for path in (root+"runs/12", root+"runs/11/logs", root+"runs/11/attempts/2/jobs", "repos/elsewhere/actions/runs/11"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    actions.request(path)
        with tempfile.TemporaryDirectory() as temp, patch.object(verifier, "github_get") as download:
            actions.download(22, Path(temp)/"one.zip")
            args = download.call_args.args
            self.assertEqual((args[0], args[2]), (root+"artifacts/22/zip", 65536))

    def test_window_manifest_and_serving_source_fail_closed(self):
        with self.assertRaises(ValueError):
            verifier.collect(self.manifest, "1" * 64, self.cloud, self.site)
        self.assertEqual(self.site.requests, [])
        with self.assertRaises(ValueError):
            self.collect(clock=iter([NOW, NOW, NOW+300001]).__next__)
        self.site.data["/build-info.json"]["sha"] = "f" * 40
        with self.assertRaises(ValueError):
            self.collect()
        self.site = TestSite(self.manifest["sourceSha"])
        with patch.object(verifier, "verify_serving", side_effect=[{"app": "a"}, {"app": "b"}]), self.assertRaises(ValueError):
            self.collect()
        with patch.object(verifier, "entry_identity", side_effect=["a" * 64, "b" * 64]), self.assertRaises(ValueError):
            self.collect()

    def test_closed_credential_transport_and_no_automatic_redirect(self):
        client = verifier.DevSite("a"*40, "b"*40)
        with patch.object(verifier.http.client, "HTTPSConnection") as connection:
            conn = connection.return_value
            res = conn.getresponse.return_value
            res.status = 200
            res.read.return_value = b"{}"
            client.get("/build-info.json")
            args, kw = conn.request.call_args
            self.assertEqual(args, ("GET", "/build-info.json"))
            self.assertNotIn("Cookie", kw["headers"])
            client.get("/v1/coach/status")
            self.assertEqual(conn.request.call_args.kwargs["headers"]["Cookie"], "factory_session=" + "b"*40)
            res.status = 302
            res.getheader.return_value = "https://accounts.google.com/"
            client.get("/jems-dev.json", anonymous=True)
            self.assertNotIn("Authorization", conn.request.call_args.kwargs["headers"])
            with self.assertRaises(ValueError):
                client.get("/v1/coach/status")
            for path in ("/v1/jobs", "//elsewhere.invalid", "/v1/coach/status?x=1"):
                with self.subTest(path=path), self.assertRaises(ValueError):
                    client.get(path)
            self.assertEqual(connection.call_count, 4)
            self.assertEqual(connection.call_args.args, (verifier.HOST,))

    def test_worker_requires_matching_private_repo_protected_main_and_lightweight_tag(self):
        w = self.manifest["worker"]
        root = "repos/" + w["repository"]
        rows = {root: {"full_name": w["repository"], "private": True, "id": int(w["repositoryId"]),
                       "owner": {"id": int(w["ownerId"])}, "default_branch": "main"},
                root+"/branches/main": {"name": "main", "protected": True, "commit": {"sha": w["sha"]}}}
        for ref in ("heads/main", "tags/jems-dev-execution-" + w["sha"]):
            rows[root+"/git/ref/"+ref] = {"ref": "refs/"+ref, "object": {"type": "commit", "sha": w["sha"]}}
        self.assertEqual(self.collect(worker_api=rows.__getitem__)["observedReleaseFields"]["workerSha"], w["sha"])
        for path, key, value in ((root, "private", False), (root, "id", 7), (root+"/branches/main", "protected", False),
                                 (root+"/git/ref/heads/main", "object", {"type": "commit", "sha": "f"*40}),
                                 (root+"/git/ref/tags/jems-dev-execution-"+w["sha"], "object", {"type":"tag","sha":w["sha"]})):
            changed = copy.deepcopy(rows)
            changed[path][key] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.collect(worker_api=changed.__getitem__)
