import base64
import copy
import hashlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/environments"))
import dev_journey_evidence as reader
import dev_readiness_evidence as evidence
import dev_readiness_identity as identity
from test_environment_dev_journey_evidence import TestSite, manifest
from test_dev_stack import FakeCloud
from test_environment_dev_workshop_evidence import FixtureAPI, NOW, PRODUCER

PROBE = "d" * 40
BUILD = "668336ff-6237-4925-8760-8b1f9bb248c7"
PRIVATE = evidence.Producer(PRODUCER.controller_sha, PROBE, 123, 234)


class Actions(FixtureAPI):
    def __init__(self, report):
        super().__init__()
        self.run.update(path=PRIVATE.workflow, actor={"id": 356692244, "login": "jzwyrzyk"},
                        triggering_actor={"id": 356692244, "login": "jzwyrzyk"})
        for field in ("repository", "head_repository"):
            self.run[field].update(id=PRIVATE.repository_id, full_name=PRIVATE.repository)
        self.job.update(name=PRIVATE.job, runner_id=123, runner_group_id=234, runner_group_name="jems-dev-household-acceptance",
                        labels=["self-hosted", "jems-dev-household-acceptance"])
        self.job["steps"][0]["name"] = PRIVATE.probe_step
        self.row.update(name="dev-household-readiness-11-1")
        self.row["workflow_run"].update(repository_id=PRIVATE.repository_id, head_repository_id=PRIVATE.repository_id)
        self.data = report
        self.archive("readiness.json")

    def request(self, path):
        return super().request(path.replace(PRIVATE.repository, "example/private-dev"))

    def pages(self, path, key):
        return super().pages(path.replace(PRIVATE.repository, "example/private-dev"), key)


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.m = manifest()
        self.m["generationEnabled"] = True
        for key in ("FACTORY_COACH_APPROVED", "FACTORY_COACH_AUDIO_APPROVED", "FACTORY_NARRATION_APPROVED"):
            self.m["coachEnvironment"][key] = "true"
        self.m["worker"].update(repository=identity.WORKER, ownerId="357047835", repositoryId="1476797549")
        self.cloud = FakeCloud(self.m)
        self.site = TestSite(self.m["sourceSha"])
        rows = ({"mode": "model"}, {"reason": "READY"}, {"mode": "private"}, {"mode": "natural"})
        for route, row in zip(reader.STATUS.values(), rows):
            self.site.data[route] = {"available": True, **row}
        self.runtime = Mock()
        self.runtime.current.return_value = ({"settingsSha256": "e"*64, "sandboxSourceSha": self.m["sourceSha"]},
                                           {"month": identity.month_at(NOW), "allowanceMicroUsd": 1000, "inspectedAt": NOW-45_000,
                                            "readbackRunId": 20, "readbackJobId": 30, "generation": "123", "sha256": "a"*64})
        self.runtime.immutable.return_value = ("f"*64, {"buildId": BUILD, "statementSha256": "b"*64})
        self.api = Actions(self.collect(capture_probe=PROBE))

    def collect(self, capture_probe=None, now=NOW, **workshop):
        args = {"capture_probe": capture_probe} if capture_probe else {
            "readiness_run": 11, "readiness_producer": PRIVATE, "readiness_actions": self.api}
        with patch.object(reader, "worker_identity", return_value=self.m["worker"]["sha"]):
            return reader.collect(self.m, reader.fingerprint(self.m), self.cloud, self.site, worker_api=Mock(),
                                  runtime=self.runtime, clock=lambda: NOW-20_000 if capture_probe else now, **args, **workshop)

    def test_offline_retention_rejects_unexpected_or_unbounded_fields_before_upload(self):
        self.assertIsNone(evidence.validate_for_retention(self.api.data, PROBE))
        for section in ("release", "retainedAllowance", "statuses", "sandboxBuild"):
            report=copy.deepcopy(self.api.data)
            report[section]["text"] = "unexpected"
            with self.subTest(section=section), self.assertRaises(ValueError):
                evidence.validate_for_retention(report, PROBE)
        for target, name, value in (("retainedAllowance","month","unknown"),
                                    ("retainedAllowance","inspectedAt",True),("sandboxBuild","buildId","unbounded")):
            report=copy.deepcopy(self.api.data)
            report[target][name] = value
            with self.subTest(field=name), self.assertRaises(ValueError):
                evidence.validate_for_retention(report, PROBE)
        report=copy.deepcopy(self.api.data)
        report["statuses"]["conversation"]["mode"]="fixture"
        with self.assertRaises(ValueError):
            evidence.validate_for_retention(report, PROBE)

    def test_typed_observation_through_original_zip_closes_only_one_cell(self):
        out = self.collect()
        proof, = out["verifiedProofs"]
        self.assertEqual({k: proof[k] for k in evidence.CELL}, evidence.CELL)
        self.assertEqual(proof["receipt"]["archiveSha256"], hashlib.sha256(self.api.bytes).hexdigest())
        self.assertEqual(proof["releaseIdentitySha256"], reader.audit.validate_identity(out["observedReleaseFields"]))
        self.assertIsNone(out["observedReleaseFields"]["familyReleaseIdentitySha256"])
        self.assertEqual(out["verifiedJourneys"], ["current-paid-capabilities"])
        self.assertEqual(len(out["outstandingProofs"]), 40)
        self.assertFalse(out["functionalAcceptanceVerified"] or out["authorizesMutation"])

    def test_versioned_drawing_and_readiness_bracket_only_the_household_art_cell(self):
        machine = reader.workshop.Producer(PRIVATE.repository, PRIVATE.repository_id, PRIVATE.controller_sha,
            ".github/workflows/dev-workshop.yml", "Persistent DEV browser", "Run reviewed machine-authenticated drawing probe", True)
        static = FixtureAPI(machine, 12)
        static.run.update(actor={"id":356692244, "login":"jzwyrzyk"}, triggering_actor={"id":356692244, "login":"jzwyrzyk"})
        entry = self.api.data["entrySha256"]
        static.data.update(version=2, machineApiDenied=True, steps=list(reader.workshop.REVISION_STEPS),
                           beforeSha256=entry, afterSha256=entry, sourceSha=self.m["sourceSha"], startedAt=NOW-19_000)
        static.archive()
        def read():
            return self.collect(workshop_run=12, producer=machine, actions=static)
        report = read()
        art, = [row for row in report["verifiedProofs"] if row["requirement"] == "original-art-drafts-and-keep"]
        self.assertEqual(art["proof"], "deployed-ui")
        self.assertEqual(art["releaseIdentitySha256"], report["releaseIdentitySha256"])
        self.assertEqual(art["receipt"]["archiveSha256"], hashlib.sha256(static.bytes).hexdigest())
        self.assertEqual(len(report["outstandingProofs"]), 39)
        self.assertNotIn(art["requirement"], report["verifiedJourneys"])
        self.assertFalse(report["functionalAcceptanceVerified"])
        for change in ({"startedAt":NOW-21_000}, {"steps":reader.workshop.STEPS}, {"sourceSha":"d"*40},
                       {"beforeSha256":"1"*64}, {"machineApiDenied":False}, {"extra":"submitted claim"}):
            with self.subTest(change=change), self.assertRaises(ValueError), patch.dict(static.data, change):
                static.archive()
                read()
        static.archive()
        with patch.dict(static.run, {"actor":{"id":356692244, "login":"substituted"}}), self.assertRaises(ValueError):
            read()
        static.data.update(version=1, steps=reader.workshop.STEPS)
        static.archive()
        self.assertEqual(len(read()["outstandingProofs"]), 40)

    def test_enrolled_android_revision_closes_only_its_physical_art_cell(self):
        from test_environment_dev_android_evidence import AndroidAPI
        tablet = AndroidAPI(run_id=12)
        entry = self.api.data["entrySha256"]
        tablet.data.update(version=2, steps=reader.android.REVISION_STEPS, sourceSha=self.m["sourceSha"],
                           beforeSha256=entry, afterSha256=entry, startedAt=NOW-19_000)
        def read():
            tablet.archive("android-workshop.json")
            return self.collect(android_run=12, android_producer=tablet.producer, android_actions=tablet)
        report = read()
        art, = [row for row in report["verifiedProofs"] if row["requirement"] == "original-art-drafts-and-keep"]
        self.assertEqual((art["surface"], art["proof"]), ("household-dev", "physical-android-tablet"))
        self.assertEqual(art["releaseIdentitySha256"], report["releaseIdentitySha256"])
        self.assertEqual(art["receipt"]["archiveSha256"], hashlib.sha256(tablet.bytes).hexdigest())
        self.assertEqual(len(report["outstandingProofs"]), 39)
        self.assertNotIn(art["requirement"], report["verifiedJourneys"])
        for change in ({"startedAt":NOW-21_000}, {"steps":reader.android.STEPS}, {"sourceSha":"0"*40},
                       {"beforeSha256":"e"*64}, {"probeSha":"c"*40}, {"androidApi":True}, {"externalResult":True}):
            with self.subTest(change=change), patch.dict(tablet.data,change), self.assertRaises(ValueError):
                read()
        with patch.dict(tablet.job,{"runner_id":999}), self.assertRaises(ValueError):
            read()
        tablet.data.update(version=1, steps=reader.android.STEPS)
        self.assertEqual(len(read()["outstandingProofs"]),40)

    def test_receipt_cannot_replace_current_funding_runtime_typed_behavior_or_actor(self):
        original = copy.deepcopy(self.api.data)
        for field, value in (("surface", "private-family-dev"), ("proof", "live-voice-ui"), ("probeSha", "1"*40),
                             ("workerSettingsSha256", "e"*63+"f"), ("retainedAllowance", {}), ("statuses", {"available": True}),
                             ("releaseIdentitySha256", "f"*64), ("entrySha256", "2"*64), ("startedAt", True)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.api.data = {**original, field: value}
                self.api.archive("readiness.json")
                self.collect()
        for field, value in (("sourceSha", "d"*40), ("familyReleaseIdentitySha256", "1"*64),
                             ("sandboxSha256","2"*64), ("householdConfigurationSha256","3"*64)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.api.data = {**original, "release": {**original["release"], field: value}}
                self.api.data["releaseIdentitySha256"] = reader.audit.digest(self.api.data["release"])
                self.api.archive("readiness.json")
                self.collect()
        self.api = Actions(original)
        with self.assertRaises(ValueError):
            self.collect(now=NOW+288_000)
        self.api.job["runner_id"] += 1
        with self.assertRaises(ValueError):
            self.collect()
        self.api = Actions(original)
        self.api.run["actor"]["id"] = 1
        with self.assertRaises(ValueError):
            self.collect()
        self.api = Actions(original)
        self.api.bytes += b"x"
        with self.assertRaises(ValueError):
            self.collect()
        self.api = Actions(original)
        self.site.data[reader.STATUS["generation"]] = {"available": False, "reason": "ALLOWANCE_REQUIRED"}
        with self.assertRaises(ValueError):
            self.collect()

    def test_changing_release_during_capture_and_during_artifact_intake(self):
        old = self.runtime.current.return_value
        changed = (old[0], {**old[1], "sha256": "b"*64})
        for probe in (PROBE, None):
            with self.subTest(probe=probe), self.assertRaisesRegex(ValueError, "funding changed"):
                self.runtime.current.side_effect = [old, changed]
                self.collect(capture_probe=probe)
        self.runtime.current.side_effect = None
        self.site.session = None
        with self.assertRaisesRegex(ValueError, "Authorized household session"):
            self.collect()

    def test_private_template_and_verifier_require_the_same_restricted_producer(self):
        template = (ROOT / "scripts/environments/templates/dev-household-readiness.yml").read_text()
        for value in (PRIVATE.repository, str(PRIVATE.repository_id), PRIVATE.workflow, PRIVATE.job, PRIVATE.probe_step,
                      "labels: [self-hosted, jems-dev-household-acceptance]", "github.ref_protected", "github.run_attempt == '1'",
                      "REVIEWED_PROBE: INSTALL_REVIEWED_PUBLIC_PROBE_SHA", 'test "$(git -C probe rev-parse HEAD)" = "$REVIEWED_PROBE"',
                      "--capture-readiness", "uses: ./controller/.github/actions/retain-workshop"):
            self.assertIn(value, template)
        dispatch = template.split("  workflow_dispatch:\n", 1)[1].split("permissions:", 1)[0]
        self.assertEqual([line.strip() for line in dispatch.splitlines() if line.startswith("      ") and not line.startswith("        ")], ["attend_studio:"])
        self.assertIn("        type: boolean\n        default: false", dispatch)
        self.assertNotIn("id-token:", template)
        import re
        self.assertEqual(re.findall(r"(?m)^\s*uses: (\S+)",template), ["./controller/.github/actions/retain-workshop"] * 2)
        attended = template.split("- name: Retain the separate attended Studio observation", 1)[1].split("- name:", 1)[0]
        self.assertIn("if: ${{ inputs.attend_studio }}", attended)
        self.assertIn("JEMS_WORKSHOP_KIND: attended-studio", attended)

    def test_worker_variables_require_all_effective_settings_and_protected_hash(self):
        w = self.m["worker"]
        cfg = {**{k: self.m[k] for k in ("version", "environment", "projectId", "projectNumber", "region", "sourceSha", "generationEnabled")},
               "worker": {k:v for k,v in w.items() if not k.startswith("github")}, "sandboxImage": self.m["images"]["sandbox"],
               "sandboxSourceSha": self.m["sourceSha"]}
        values = dict(zip(identity.VARIABLES, ["true", w["sha"], w["repository"], w["repositoryId"], json.dumps(cfg)]))
        def make_get(overrides):
            def get(path):
                if "/environments/" in path:
                    return {"total_count": len(overrides), "variables": overrides}
                name = path.split("/")[-1]
                return {"name": name, "value": values[name]}
            return get
        self.assertEqual(identity.worker_settings(self.m, make_get([]))["settingsSha256"], reader.audit.digest(cfg))
        with self.assertRaises(ValueError):
            identity.worker_settings(self.m, make_get([{"name": "JEMS_DEV_ENABLED", "value": "false"}]))
        with patch.dict("os.environ", {"JEMS_DEV_READINESS_WORKER_CONFIG_SHA256": "8"*64}), self.assertRaises(ValueError):
            evidence.Runtime(make_get([]), Mock()).current(self.m, "d"*64, NOW)

class IdentityTests(unittest.TestCase):
    def test_image_members_and_actual_served_bytes_include_runtime_overrides(self):
        members = {"index.html": b"source", "factory-config.json": b"{}", "sw.js": b"offline",
                   "build-info.json": b"{}", "assets/split.js": b"split", "picture.webp": b"image"}
        def archive(path, unsafe=None):
            with tarfile.open(path, "w") as out:
                for name, data in members.items():
                    item = tarfile.TarInfo("app/site/" + name)
                    item.size = len(data)
                    out.addfile(item, io.BytesIO(data))
                if unsafe:
                    item = tarfile.TarInfo("app/site/" + unsafe)
                    item.type = tarfile.SYMTYPE
                    item.linkname = "/etc/hosts"
                    out.addfile(item)
        served = {**members, **{k:b"server" for k in identity.DYNAMIC}, "index.html": b"served"}
        site = Mock()
        site.get_asset.side_effect = served.__getitem__
        run = lambda args, **kw: archive(args[-1])
        with patch.object(identity.subprocess, "run", side_effect=run):
            fingerprint = identity.frontend({"images":{"app":"image"}}, site)
            self.assertEqual(fingerprint, reader.audit.digest([identity.bundle.inspect_bytes(k, served[k]) for k in sorted(served)]))
            served["assets/split.js"] = b"stale"
            with self.assertRaises(ValueError):
                identity.frontend({"images":{"app":"image"}}, site)
        with tempfile.TemporaryDirectory() as tmp:
            for unsafe in ("other.js", "../private.js", "v1/voice.js"):
                file = Path(tmp)/"site.tar"
                archive(file, unsafe)
                with self.assertRaises(ValueError):
                    identity.image_files(file)

    def test_real_dsse_signature_on_exact_sandbox_build_with_independent_public_key(self):
        image = manifest()["images"]["sandbox"]
        name, digest = image.split("@sha256:")
        keytype = b"application/vnd.in-toto+json"
        body = {"_type":"https://in-toto.io/Statement/v1", "predicateType":"https://slsa.dev/provenance/v1",
                "subject":[{"name":"https://"+name, "digest":{"sha256":digest}}],
                "predicate":{"runDetails":{"builder":{"id":"https://cloudbuild.googleapis.com/GoogleHostedWorker"},
                "metadata":{"invocationId":"https://cloudbuild.googleapis.com/v1/projects/jems-jzw-dev/locations/us-east5/builds/"+BUILD}}}}
        raw = json.dumps(body).encode()
        pae = b"DSSEv1 28 " + keytype + b" " + str(len(raw)).encode() + b" " + raw
        real = subprocess.run
        with tempfile.TemporaryDirectory() as tmp:
            key = str(Path(tmp)/"test-key.pem")
            real(["openssl","ecparam","-name","prime256v1","-genkey","-noout","-out",key],check=True)
            sig = real(["openssl","dgst","-sha256","-sign",key],input=pae,capture_output=True,check=True).stdout
            env = {"payloadType":keytype.decode(), "payload":base64.b64encode(raw).decode(),
                   "signatures":[{"keyid":identity.KEY, "sig":base64.b64encode(sig).decode()}]}
            cloud = Mock()
            cloud.run.return_value = {"image_summary":{"fully_qualified_digest":image}, "provenance_summary":{"provenance":[
                {"kind":"BUILD","resourceUri":"https://"+image,"envelope":env}]}}
            def verify(args, **kw):
                if args[0] == "gcloud":
                    self.assertIn("--key=google-hosted-worker", args)
                    self.assertIn("--project=verified-builder", args)
                    return real(["openssl","pkey","-in",key,"-pubout","-out",args[args.index("--output-file")+1]],check=True)
                return real(args, **kw)
            with patch.object(identity.subprocess, "run", side_effect=verify):
                self.assertEqual(identity.signed_sandbox(cloud,image,BUILD), hashlib.sha256(raw).hexdigest())
                with self.assertRaises(ValueError):
                    identity.signed_sandbox(cloud,image,BUILD.replace("66","77"))
                env["payload"] = base64.b64encode(raw+b" ").decode()
                with self.assertRaises(subprocess.CalledProcessError):
                    identity.signed_sandbox(cloud,image,BUILD)
                env["signatures"][0]["keyid"] = identity.KEY.replace("verified-builder","example-dev")
                with self.assertRaises(ValueError):
                    identity.signed_sandbox(cloud,image,BUILD)
