from pydantic import BaseModel


class APIRoutingConfig(BaseModel):
    """API routing configuration for infrastructure layer."""

    # API path prefixes
    auth_prefix: str
    api_prefix: str

    # Exact paths of the routes that receive files and may carry the large body cap. Any other path gets the default.
    file_body_paths: frozenset[str] = frozenset()

    # Static file endpoints
    favicon_endpoint: str
    robots_endpoint: str
    manifest_endpoint: str
    openapi_endpoint: str
    docs_endpoint: str
    redoc_endpoint: str

    @property
    def api_prefixes(self) -> tuple[str, ...]:
        """Get tuple of API prefixes for filtering."""
        return (self.auth_prefix, self.api_prefix, "/health", "/ready")

    @property
    def static_endpoints(self) -> tuple[str, ...]:
        """Get tuple of static file endpoints."""
        return (
            self.favicon_endpoint,
            self.robots_endpoint,
            self.manifest_endpoint,
            self.openapi_endpoint,
            self.docs_endpoint,
            self.redoc_endpoint,
        )

    def is_api_path(self, path: str) -> bool:
        """Check if path should be handled by FastAPI."""
        # Check prefixes
        for prefix in self.api_prefixes:
            if path == prefix or path.startswith(f"{prefix}/"):
                return True

        # Check exact endpoints
        return path in self.static_endpoints
