import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { runCheck } from "./check-test-database-isolation";

describe("check-test-database-isolation", () => {
  let rootDir: string;
  let testFile: string;

  beforeEach(() => {
    rootDir = fs.mkdtempSync(path.join(os.tmpdir(), "test-db-isolation-"));
    testFile = path.join(rootDir, "tests", "integration", "test_app.py");
    fs.mkdirSync(path.dirname(testFile), { recursive: true });
  });

  afterEach(() => {
    fs.rmSync(rootDir, { recursive: true, force: true });
  });

  const writeTest = (source: string): void => {
    fs.writeFileSync(testFile, source);
  };

  it("flags TestClient lifespan startup against the shared integration database", () => {
    writeTest(`
def test_login(
    integration_database_url: str,
) -> None:
    app = create_app_factory()
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
`);

    const issues = runCheck(rootDir);
    expect(issues).toHaveLength(1);
    expect(issues[0].message).toContain("empty_database_url");
  });

  it("allows application startup against a dedicated database", () => {
    writeTest(`
def test_login(empty_database_url: str) -> None:
    app = create_app_factory()
    with TestClient(app):
        pass
`);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("allows shared database tests that do not start an application lifespan", () => {
    writeTest(`
async def test_repository(integration_database_url: str) -> None:
    session = make_session(integration_database_url)
    await session.commit()
`);

    expect(runCheck(rootDir)).toHaveLength(0);
  });

  it("requires a reason for an explicit exemption", () => {
    writeTest(`
def test_login(integration_database_url: str) -> None:
    # lint: shared-db-lifespan-exempt
    with TestClient(create_app_factory()):
        pass
`);

    expect(runCheck(rootDir)).toHaveLength(1);
  });

  it("allows an explicit exemption with a reason", () => {
    writeTest(`
def test_login(integration_database_url: str) -> None:
    # lint: shared-db-lifespan-exempt - verifies cross-startup persistence
    with TestClient(create_app_factory()):
        pass
`);

    expect(runCheck(rootDir)).toHaveLength(0);
  });
});
