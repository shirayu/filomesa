# Third-Party License Compatibility

FiloMesa is distributed under `AGPL-3.0-only`, declared by `pyproject.toml` and
the repository license text. The inventory generator checks every included
third-party license against the reviewed compatibility policy in
`config/licenses/compatibility.json`. `task lint:licenses` regenerates the
development inventory and fails when an expression is incompatible or has not
been reviewed. Production image generation applies the same policy to its
application dependencies before writing its inventory.

The policy checks bundled npm modules and runtime Python distributions. The
inventory also includes Debian packages, but their co-installation in the same
image is not by itself evidence that they form a combined work with FiloMesa;
the checker therefore does not treat those separate OS packages as application
dependencies. It accepts only reviewed identifiers and known legacy labels for
the checked ecosystems. For a compound declaration, every listed license must
be accepted; `OR` is not used to bypass an unreviewed or incompatible option. A
new license therefore requires an explicit policy review before it can enter
the application dependency inventory.

This is a conservative repository gate, not a determination of whether two
specific works form one combined work. Compatibility can depend on how a
component is used and distributed. The policy is based on the [GNU license
compatibility guidance](https://www.gnu.org/licenses/license-compatibility.html),
including the [AGPLv3/GPLv3 compatibility provision](https://www.gnu.org/licenses/gpl-faq.html#v3Notwithstanding);
the checker does not replace review of a component's actual terms and usage.
