import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-test-external-io-timeouts";

describe("check-test-external-io-timeouts", () => {
  let testDir: string;
  let testsRoot: string;

  beforeEach(() => {
    testDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-external-io-"));
    testsRoot = path.join(testDir, "tests");
    fs.mkdirSync(testsRoot, { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(testDir, { recursive: true, force: true });
  });

  const writeTest = (relativePath: string, content: string): void => {
    const file = path.join(testsRoot, relativePath);
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, content);
  };

  it("flags requests calls without timeout", () => {
    writeTest(
      "e2e/test_api.py",
      `
import requests

def test_api():
    requests.get("http://localhost:8000/health")
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("timeout=");
  });

  it("allows requests calls with timeout", () => {
    writeTest(
      "e2e/test_api.py",
      `
import requests

def test_api():
    requests.post(
        "http://localhost:8000/auth/login",
        data={"username": "u"},
        timeout = 10,
    )
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it.each(["put", "delete", "head", "options"])("flags requests.%s calls without timeout", (method) => {
    writeTest(
      "e2e/test_api.py",
      `
import requests

def test_api():
    requests.${method}("http://localhost:8000/resource")
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain(`requests.${method}()`);
  });

  it("ignores requests calls mentioned inside strings and comments", () => {
    writeTest(
      "e2e/test_api.py",
      `
def test_docs():
    sample = """
    requests.get("http://localhost:8000/health")
    """
    inline = 'requests.post("http://localhost:8000/login")'
    # requests.delete("http://localhost:8000/resource")
    assert sample
    assert inline
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags urllib urlopen calls without timeout", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
import urllib.request

def fetch(url):
    return urllib.request.urlopen(url)
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("urlopen");
  });

  it("flags request urlopen alias calls without timeout", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
import urllib.request as request

def fetch(url):
    return request.urlopen(url)
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("urlopen");
  });

  it("allows urllib urlopen calls with timeout", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
import urllib.request

def fetch(url):
    return urllib.request.urlopen(url, timeout=3)
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags S3 awaits that are not guarded by _await_with_timeout", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
from filomesa.infrastructure.storage.s3 import S3StorageService

async def test_storage(s3_storage: S3StorageService):
    await s3_storage.put("key", data, "image/jpeg")
`,
    );

    const issues = runCheck(testDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("_await_with_timeout");
  });

  it("ignores unit S3 storage tests because they use mocked clients", () => {
    writeTest(
      "unit/infrastructure/storage/test_s3_storage.py",
      `
from filomesa.infrastructure.storage.s3 import S3StorageService

async def test_storage(svc: S3StorageService):
    await svc.put("key", data, "image/jpeg")
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows S3 awaits guarded by _await_with_timeout", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
from filomesa.infrastructure.storage.s3 import S3StorageService

async def test_storage(s3_storage: S3StorageService):
    await _await_with_timeout(s3_storage.put("key", data, "image/jpeg"), "put")
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows direct aioboto3 calls inside _await_with_timeout", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
import aioboto3

async def create_bucket(s3):
    await _await_with_timeout(
        s3.create_bucket(Bucket="test-bucket"),
        "bucket creation",
    )
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("allows guarded S3 awaits when wrapper arguments contain nested calls and strings", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
from filomesa.infrastructure.storage.s3 import S3StorageService

async def test_storage(s3_storage: S3StorageService):
    await _await_with_timeout(
        s3_storage.copy_prefix("source(key)", make_target("dest)")),
        "copy_prefix() should not confuse the parser",
    )
`,
    );

    expect(runCheck(testDir)).toHaveLength(0);
  });

  it("flags additional S3 methods that require _await_with_timeout in integration storage tests", () => {
    writeTest(
      "integration/storage/test_storage.py",
      `
from filomesa.infrastructure.storage.s3 import S3StorageService

async def test_storage(s3_storage: S3StorageService):
    await s3_storage.copy_prefix("source", "dest")
    await s3_storage.head_object("key")
`,
    );

    const issues = runCheck(testDir);
    expect(issues.map((issue) => issue.message)).toEqual([
      "S3/SeaweedFS await for copy_prefix() must be wrapped in _await_with_timeout(...).",
      "S3/SeaweedFS await for head_object() must be wrapped in _await_with_timeout(...).",
    ]);
  });
});
