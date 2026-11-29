# DragonZpyder native Android — v0.9.3 V3 engineering candidate

Native Android Activity and Kotlin/Jetpack Compose chat. No embedded WebView. The first-party Web API selects its runtime using `GET /dz/status`. The APK never falls back to Operly after an explicit first-party cutover. Compatibility mode remains available only when the server explicitly returns false.

## Build
JDK 17, Android SDK 36, Gradle 8.11.1. Minimum API 26.
```sh
cd android
bash prepare-brand.sh
gradle :app:assembleDebug :app:lintDebug :app:testDebugUnitTest
```

The GitHub Actions Android APK workflow checks the cookie and route contracts, builds and lints, runs parser tests and Android emulator tests on API 36 and API 26, then verifies and uploads a debug APK. This is not a production release.

## Runtime capability boundaries
- First-party: password login, Google login/signup, user-scoped encrypted session, profile, Personal Agent and its conversation history, explicit selection of existing authorized MCP accounts.
- Compatibility: legacy email signup/verification/reset, Discord device ticket flow (only if advertised by backend), AI Mesh chat and supported media, account/session/workspace views, legacy/Kernel approvals and workflow listing.
- First-party voice, Mesh, email recovery, Discord mobile handoff, and task/approval management are **not** exposed by the current server contract. Never send legacy credentials or call legacy routes in first-party mode. Use the website to authorize new MCP accounts; native selection uses only opaque connection aliases.
- Camera capture uses a dedicated non-exported FileProvider, sampled decoding, and bounded upload. Prior attachment payloads are not resent automatically; context omission is disclosed.

## v1.0 gates — remain open
1. New Android CI on both supported SDK levels; test reports retained.
2. Verify real authorized account login, Google onboarding, logout, cold start, and both runtime modes against their actual endpoints. No production business mutations in tests.
3. Verify account isolation, lifecycle/process restoration, keyboard, adaptive layouts, TalkBack, large fonts, slow/offline networks, unknown mutation outcomes, and physical-device install/update.
4. Complete server-supported idempotency and Agent streaming/cancellation; reconcile unknown execution outcomes without replay.
5. Complete first-party MCP authorization, workflow and approval integration, rich response rendering and realtime voice only after server contracts exist.
6. Production signing, signed AAB, release-mode tests, Play requirements, privacy disclosures, crash/performance monitoring.

Release signing uses `DZ_ANDROID_KEYSTORE`, `DZ_ANDROID_STORE_PASSWORD`, `DZ_ANDROID_KEY_ALIAS`, and `DZ_ANDROID_KEY_PASSWORD` supplied through an authorized secure environment. Never commit keys or passwords. Debug builds are for testing only.

The brand preparation command generates `R.drawable.brand_icon` as a vector from the shared `web/frontend/src/dz-mark.svg`; Android build and device verification are still required for changes.

V3 native parity foundation: Library and Activity use native Compose inventory views, backed by existing authenticated API records. Restored chat includes generated file receipts. Core palette matches web; voice remains separately available while drafting where supported. Native workflow detail and cancellation still use the existing host dialogs. Full device verification and APK build pending.

## V3 direct distribution and updates

The updater checks the latest stable Android release manifest on foreground entry (at most daily), and Settings offers a manual check and optional automatic download on an unmetered connection. It sends no account cookies. It selects the installed device ABI where available, enforces bounded downloads, verifies SHA-256, package ID, strictly increasing version code and the installed signing certificate. Android's system installer requires user confirmation and, where necessary, installation-source permission. Play-installed copies defer to Play. A debug-signed Thanksgiving beta may need a one-time uninstall/reinstall to move to the stable release key; export any unsynced local data first. Do not promise silent installation or cross-key updates.

The protected `Android Signed Release` workflow checks exact-commit Android CI, builds a signed universal APK, arm64-v8a and x86_64 standalone APKs, and an AAB. It validates signatures and 16 KiB alignment and records actual size/digest. The optional `publish` input creates a stable immutable versioned GitHub release, after enforcing signer continuity and increasing version. It never publishes a debug APK as a stable update. Signing configuration and physical device qualification are required; Play publication is separate. The native WebRTC and math dependencies remain; shrinking is deferred until release-mode tests establish JNI/reflection compatibility.

Native Library follows bounded pagination, exposes revision lineage and retained document-source editing; text editing is bounded to 64 KiB. Structured documents use JSON source editing rather than a full visual Office editor. Server-regenerated revisions preserve original bytes. Workflow details display recorded phase plan and wake time and allow explicitly confirmed server resume. Existing live voice, dictation and speech playback are retained; audio-only voice is not equivalent to full web agent voice. CI and physical-device verification pending.
