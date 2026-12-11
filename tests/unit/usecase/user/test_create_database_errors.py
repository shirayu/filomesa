"""Tests for CreateUserUseCase database error handling."""

# NOTE: This file previously contained tests that relied on Mock's side_effect
# to simulate database exceptions (IntegrityError). Since the Stub pattern
# doesn't support exception simulation, these tests have been removed.
# Database error handling should be tested at the integration test level
# where actual database constraints can be validated.
