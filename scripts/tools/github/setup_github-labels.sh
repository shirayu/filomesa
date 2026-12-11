#!/bin/bash
set -e

echo "Setting up GitHub labels..."

# Delete default labels
gh label delete "bug" --yes || true
gh label delete "dependencies" --yes || true
gh label delete "documentation" --yes || true
gh label delete "duplicate" --yes || true
gh label delete "enhancement" --yes || true
gh label delete "github_actions" --yes || true
gh label delete "good first issue" --yes || true
gh label delete "help wanted" --yes || true
gh label delete "invalid" --yes || true
gh label delete "question" --yes || true
gh label delete "wontfix" --yes || true

# Priority labels
gh label create "priority: critical" --color "b60205" --description "Highest priority, needs immediate attention" || true
gh label create "priority: high" --color "d93f0b" --description "High priority" || true
gh label create "priority: medium" --color "fbca04" --description "Medium priority" || true
gh label create "priority: low" --color "0e8a16" --description "Low priority" || true

# Type labels
gh label create "type: bug" --color "b60205" --description "Something isn't working" || true
gh label create "type: enhancement" --color "84b6eb" --description "New feature or request" || true
gh label create "type: documentation" --color "c5def5" --description "Improvements or additions to documentation" || true

gh label create "type: breaking-change" --color "b60205" --description "Changes that break existing functionality" || true
gh label create "type: refactor" --color "fef2c0" --description "Code refactoring without feature changes" || true
gh label create "type: testing" --color "c2e0c6" --description "Related to testing" || true
gh label create "type: security" --color "ee0701" --description "Security related issues" || true
gh label create "type: performance" --color "fbca04" --description "Performance improvements" || true
gh label create "type: meta" --color "84ac06" --description "Meta issues" || true

# Status labels
gh label create "status: blocked" --color "e99695" --description "Blocked by other issues or dependencies" || true
gh label create "status: in-progress" --color "ededed" --description "Currently being worked on" || true
gh label create "status: needs-review" --color "fbca04" --description "Needs code review" || true
gh label create "status: needs-info" --color "d4c5f9" --description "Needs more information" || true
gh label create "status: wont-fix" --color "ffffff" --description "This will not be worked on" || true

# Area labels
gh label create "area: api" --color "5319e7" --description "API related changes" || true
gh label create "area: database" --color "1d76db" --description "Database related changes" || true
gh label create "area: ci" --color "000000" --description "Continuous Integration" || true
gh label create "area: backend" --color "d73a4a" --description "Backend related changes" || true
gh label create "area: frontend" --color "0075ca" --description "Frontend related changes" || true

echo "Labels setup completed!"
