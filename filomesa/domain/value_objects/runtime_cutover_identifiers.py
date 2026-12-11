"""Runtime cutover ledger identifier value objects.

Split out of `identifiers.py` to keep that file under the repository's file
line-count limit; these types are only used by the ordered runtime cutover
ledger (state machine, adapters, repository, CLI).
"""

from typing import Annotated

from pydantic import Field

ReleaseGeneration = Annotated[int, Field(ge=1, description="Ordered cutover release generation")]
TransitionGeneration = Annotated[int, Field(ge=1, description="Monotonic cutover transition generation")]

PreflightNonce = Annotated[str, Field(min_length=32, description="One-shot cutover preflight nonce")]
BackupIdentity = Annotated[str, Field(min_length=1, description="Verified migration backup identity")]
EnvironmentIdentity = Annotated[str, Field(min_length=1, description="Deployment environment identity")]
DeploymentIdentity = Annotated[str, Field(min_length=1, description="Deployment set identity")]
ReleaseIdentity = Annotated[str, Field(min_length=1, description="Runtime release identity")]
MigrationIdentity = Annotated[str, Field(min_length=1, description="Immutable migration identity")]
SchemaIdentity = Annotated[str, Field(min_length=1, description="Expected database schema identity")]
ArtifactDigest = Annotated[
    str,
    Field(pattern=r"^[0-9a-f]{64}$", description="Lowercase SHA-256 artifact digest"),
]

GatewayGeneration = Annotated[str, Field(min_length=1, description="Traffic gateway routing generation identity")]
CloseIntentId = Annotated[
    str, Field(min_length=1, description="Traffic-close intent identity, stable across close retries")
]
ReadbackProofIdentity = Annotated[
    str, Field(min_length=1, description="Authoritative read-back proof identity supplied by the caller")
]

__all__ = [
    "ReleaseGeneration",
    "TransitionGeneration",
    "PreflightNonce",
    "BackupIdentity",
    "EnvironmentIdentity",
    "DeploymentIdentity",
    "ReleaseIdentity",
    "MigrationIdentity",
    "SchemaIdentity",
    "ArtifactDigest",
    "GatewayGeneration",
    "CloseIntentId",
    "ReadbackProofIdentity",
]
