# Kasa private development and public update migration

**Do not change visibility or remove the current public repository.** Installed
versions already use its public update feed. Past MIT releases remain available
under their original license; retain the license and third-party notices.

1. Create an empty PRIVATE repository under TechVisionGh named
   kasa-screen-reader-private. Verify that visibility is private and that the
   approved developer account and GitHub Actions have access. Copy the verified
   latest main history to the new private repository (no new proprietary work
   should be committed to the old public repository). Disable public-source
   development after the transition, but keep its current releases and
   version.json accessible without sign-in. The public repository is the legacy
   distribution bridge; its automatically generated source archives contain old
   already-public code, not private development history.
2. On a trusted owner-controlled computer, generate an Ed25519 release signing
   key using the maintained cryptography library. Store the private 32-byte key
   in an encrypted backup/password manager, not a repository, chat, artifact,
   installer, build log, or shared workspace. The base64-encoded public key is
   committed to PUBLIC_KEY in src/kasa_sr/core/update_signature.py. The base64
   encoding of the private key is entered directly in the private repository's
   Actions secret KASA_UPDATE_SIGNING_KEY. The publishing job also needs a
   narrowly scoped KASA_RELEASE_TOKEN with contents write permission only to
   the existing public release repository. Restrict release authority and main
   branch changes to trusted maintainers. Keep pull-request builds unprivileged.
3. Use a higher source version for the first signed transition release. Build
   and test both Windows installer architectures, including the native module
   verification. The private publish job refuses to publish without a matching
   signing key and publishes only installer files, hashes, notes and signed
   version.json to the public bridge. Never push private commits, branches,
   workflow artifacts, build directories, or source archives to the public
   repository. Check the resulting public asset hashes and signing status.
4. Test a real upgrade from versions 0.55.103 and 0.55.105 on supported Windows
   systems and a manual installer recovery path. Confirm speech, assistant,
   keyboard navigation, existing settings, startup, and updater behavior.
   Verify that pinned Kasa refuses an unsigned, changed or older manifest.
   An old installation can still receive the first signed transition through
   its existing HTTPS feed; authentication applies only after that pinned
   build is installed. There is no secure remote reset of a lost pinned key:
   retain secure backups and plan a signed key rotation before retiring a key.
5. Obtain a trusted Windows Authenticode signing certificate separately,
   preferably hardware-backed or a managed signing service. Sign and timestamp
   executables and installers before computing manifest hashes. Verify publisher
   identity and signature during the release process. A signed manifest is
   not an Authenticode signature and does not replace it.

Native compilation is resistance to casual extraction, not encryption. No
runtime secret, debugger blocking, or always-online license restriction is
needed for ordinary screen reading. The existing package size and native
self-test gates must pass before any Windows release is offered.
