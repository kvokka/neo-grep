"""Hand-written query source. build.py resolves anchors to exact lines at commit 1b86da638c.

S(path, start, end=None, g=2): start = line number or a literal unique substring of the start line.
end: None = end of the block (braces / indentation / markdown section / paragraph);
int = absolute end line when start is a number, line count when start is an anchor; str = end anchor.
"""

from query_lookups import add_lookups
from query_spans import MB, MN, QUERIES, SV, WB, S, q, sym

# ---------------------------------------------------------------- apps/server
q("nlc-001", "nl-code",
  "which waiting follow-up turns get sent first when sub-agent completion notices and user messages are both pending",
  S(SV + "orchestration-v2/QueuedRunOrder.ts", "export function queuedRunsInDeliveryOrder"),
  S(SV + "orchestration-v2/QueuedRunOrder.ts", "export function isAutomaticCompletionRun", g=1))
q("nlc-002", "nl-code",
  "at boot, drop leftover per-repository preferences that belong to removed projects",
  S(SV + "provider/ProjectSettingsOverrideSweep.ts", "export const sweep"),
  S(SV + "provider/ProjectSettingsOverrideSweep.ts", "export function deletedProjectOverridePatch"))
q("cfg-001", "config-error",
  "Failed to sweep orphaned project settings overrides",
  S(SV + "provider/ProjectSettingsOverrideSweep.ts", "Failed to sweep orphaned", 1),
  S(SV + "provider/ProjectSettingsOverrideSweep.ts", "export const sweep", g=1))
q("nlc-003", "nl-code",
  "hide cookies, bearer values and passwords from an incoming HTTP hook before it is shown to the agent or logged",
  S(SV + "scheduledTasks/webhookTemplate.ts", "export function redactHeaders"),
  S(SV + "scheduledTasks/webhookTemplate.ts", "export function redactQuery"),
  S(SV + "scheduledTasks/webhookTemplate.ts", "const CREDENTIAL_NAME =", 2))
q("cfg-002", "config-error",
  "error: redirect URL does not belong to the current sign-in",
  S(SV + "provider/antigravityCallback.ts", "export const validateAntigravityCallbackUrl"),
  S("packages/shared/src/oauthCallback.ts", "export function oauthCallbackUrl"),
  S("packages/shared/src/codexAuthHandoff.ts", "export function codexCallbackUrl"),
  notes="Message appears in three validators; all three answer.")
q("nli-001", "nl-ident",
  "how does validateAntigravityCallbackUrl decide a pasted Google redirect is genuine",
  S(SV + "provider/antigravityCallback.ts", "export const validateAntigravityCallbackUrl"))
q("cfg-003", "config-error",
  "env flag to turn off batching of provider commits",
  S(SV + "orchestration-v2/ProviderCommitBatch.ts", "export const enabled = Config.Boolean", 4),
  notes="Paraphrased; the variable is T3CODE_PROVIDER_COMMIT_BATCHING.")
q("nlc-004", "nl-code",
  "priority order between threads the user is looking at, main threads and subagents when flushing event writes, and how long before a waiting one is bumped",
  S(SV + "orchestration-v2/ProviderCommitBatch.ts", "const rank = (stream: StreamState"),
  S(SV + "orchestration-v2/ProviderCommitBatch.ts", "const nextBatch = (now: number)", g=1),
  S(SV + "orchestration-v2/ProviderCommitBatch.ts", "const STARVATION_MILLIS", 1, g=1))
q("nlc-005", "nl-code",
  "frozen copy of the link parser that old schema upgrade steps use to turn a code-review page address into host, repo and number",
  S(SV + "persistence/Migrations/legacyThreadPullRequestKey.ts", "function parseChangeRequestUrl"),
  S(SV + "persistence/Migrations/legacyThreadPullRequestKey.ts", "export function legacyThreadPullRequestKey"))
q("nlc-006", "nl-code",
  "pick which download of Google's agent command-line tool fits the current OS and CPU, including alpine-style linux",
  S(SV + "provider/antigravityCliRelease.ts", "export function antigravityCliTarget"),
  S(SV + "provider/antigravityCliRelease.ts", "export function parseAntigravityCliRelease"))
q("cfg-004", "config-error",
  "linked_environments_off",
  S(SV + "peer/linkThreadHttp.ts", 'refusal(403, "linked_environments_off")', 1),
  S(SV + "mcp/McpHttpServer.ts", "const linkedEnvironmentsOff ="),
  S(SV + "peer/PeerThreadRelay.ts", 'code === "linked_environments_off"', 3))
q("nlc-007", "nl-code",
  "when importing tool servers from another agent's config file, keep ${VAR} placeholders but make the user retype literal credentials",
  S(SV + "mcp/AgentMcpServers.ts", "function variables(record: unknown"),
  S(SV + "mcp/AgentMcpServers.ts", "const REFERENCE = /^(?:(?:Bearer"))
q("nlc-008", "nl-code",
  "substitute ${NAME:-fallback} placeholders in configured tool launch commands, dropping entries whose value is missing",
  S(SV + "mcp/mcpEnvironmentReferences.ts", "export function expandEnvironmentReferences"),
  S(SV + "mcp/mcpEnvironmentReferences.ts", "export const REFERENCE", 1, g=1))
q("nli-002", "nl-ident",
  "how is the hookId of a workflow hook built and kept unique",
  S(SV + "workflows/Workflows.ts", "export const hookId", 2),
  S(SV + "workflows/Workflows.ts", "const hookPart =", 1),
  S(SV + "workflows/Workflows.ts", 'export const HOOK_PREFIX = "wf-"', 1, g=1))
q("sym-001", "symbol",
  "claudeSubscriptionLabel",
  S(SV + "provider/ClaudeProvider.ts", "function claudeSubscriptionLabel"))
q("cfg-005", "config-error",
  "\"Duplicate attachment ids are not allowed\"",
  S(SV + "orchestration-v2/AttachmentClaims.ts", "Duplicate attachment ids are not allowed", 1),
  S(SV + "orchestration-v2/AttachmentClaims.ts", "export const claimPendingAttachments", g=1))
q("nlc-009", "nl-code",
  "before shrinking the local database file, make sure its folder and the scratch directory both have room for the copy",
  S(SV + "persistence/DatabaseMaintenance.ts", "export const reclaimSpaceShortfall"),
  S(SV + "persistence/DatabaseMaintenance.ts", "const sqliteTempDirectory = Effect.gen", g=1))
q("cfg-006", "config-error",
  "which environment variable moves sqlite's scratch files elsewhere, and where is it read",
  S(SV + "persistence/DatabaseMaintenance.ts", "const sqliteTempDirectory = Effect.gen"))
q("nlc-010", "nl-code",
  "print the size of the state file in human units so that just under a gibibyte does not show as 1024 MiB",
  S(SV + "persistence/DatabaseMaintenance.ts", "export const formatDatabaseBytes"))
q("nlc-011", "nl-code",
  "strip user:password and access tokens out of git remote addresses before clone progress is shown to clients",
  S(SV + "sourceControl/SourceControlRepositoryService.ts", "function redactRemoteUrl"),
  S(SV + "sourceControl/SourceControlRepositoryService.ts", "function redactUrlCredentials"),
  S(SV + "sourceControl/SourceControlRepositoryService.ts", "const URL_WITH_USERINFO =", "const URL_QUERY =", g=1))
q("nlc-012", "nl-code",
  "do not keep retrying a stop request for a turn that has already ended",
  S(SV + "orchestration-v2/EffectWorker.ts", "function isNonRetryableProviderTurnControlFailure"))
q("cfg-007", "config-error",
  "option to pick another HTTPS port when publishing the backend on the tailnet",
  S(SV + "cli/config.ts", 'const tailscaleServePortFlag = Flag.Int("tailscale-serve-port")'),
  S(SV + "cli/pair.ts", 'const tailscaleServePortFlag = Flag.Int("tailscale-serve-port")'),
  S(SV + "cli/config.ts", 'tailscaleServePort: Config.Port("T3CODE_TAILSCALE_SERVE_PORT")', g=1),
  S("docs/user/remote-access.md", "- **CLI**: Run `t3 serve --tailscale-serve`", 1, g=1))
q("cfg-008", "config-error",
  "T3CODE_DEV_AUTH_TOKEN must contain at least 32 characters",
  S(SV + "cli/config.ts", 'const DevAuthTokenConfig = Config.Redacted("T3CODE_DEV_AUTH_TOKEN")'))
q("cfg-009", "config-error",
  "which environment variable passes extra headers to the OpenTelemetry exporter",
  S(SV + "cli/config.ts", 'otlpHeaders: Config.schema(OtlpHeadersFromString, "T3CODE_OTLP_HEADERS")'),
  S("apps/desktop/src/app/DesktopConfig.ts", 'otlpHeaders: Config.schema(OtlpHeadersFromString, "T3CODE_OTLP_HEADERS")'),
  S("docs/user/telemetry.md", "`T3CODE_OTLP_*_URL` and standard", 1, g=1),
  notes="Paraphrased; T3CODE_OTLP_HEADERS. Server and desktop both read it.")
q("cfg-010", "config-error",
  "command line option that stops the server from opening a browser tab on start",
  S(SV + "cli/config.ts", 'const noBrowserFlag = Flag.Boolean("no-browser")'),
  S(SV + "cli/config.ts", 'noBrowser: Config.Boolean("T3CODE_NO_BROWSER")', g=1),
  S(SV + "serverRuntimeStartup.ts", "export const maybeOpenBrowser =", g=1),
  notes="Paraphrased; --no-browser / T3CODE_NO_BROWSER.")
q("nlc-013", "nl-code",
  "instant APFS-style duplicate of a directory tree on macOS that shares disk blocks until either side is edited",
  S(SV + "vcs/CheckoutCloner.ts", "export const CheckoutCloner = Context.Reference<"),
  S(SV + "vcs/CheckoutCloner.ts", "export const layer = Layer.effect("))
q("nlc-014", "nl-code",
  "work out when a rate-limited Google agent can be retried from Go-style durations like 1h2m3s in its error output",
  S(SV + "provider/acp/AntigravityTurnOutcome.ts", "function resetAtFrom"),
  S(SV + "provider/acp/AntigravityTurnOutcome.ts", "const GO_DURATION_PART =", g=1))
q("nli-003", "nl-ident",
  "how does turnFailure for Antigravity decide whether the thread is reusable or broken",
  S(SV + "provider/acp/AntigravityTurnOutcome.ts", "function turnFailure("))
q("nlc-015", "nl-code",
  "load the third-party ticket system integrations only on first use, and retry the module load later when it fails",
  S(SV + "issue/IssueTrackerRegistry.ts", "const make = Effect.gen"),
  S(SV + "issue/IssueTrackerRegistry.ts", "const STANDALONE_TRACKERS = new Map(["))
q("sym-002", "symbol", "PullRequestProviderRegistry",
  S(SV + "pullRequest/PullRequestProviderRegistry.ts", "export class PullRequestProviderRegistry"))
q("sym-003", "symbol", "ProjectionStoreThreadNotFoundError class",
  S(SV + "orchestration-v2/ProjectionStore.ts", "export class ProjectionStoreThreadNotFoundError"))
q("sym-004", "symbol", "makeCapturingCodexAdapter",
  S(SV + "orchestration-v2/testkit/CapturingCodexAdapter.ts", "export const makeCapturingCodexAdapter"))
q("sym-005", "symbol", "announceStartupPairingUrl",
  S(SV + "serverRuntimeStartup.ts", "export const announceStartupPairingUrl"))
q("sym-006", "symbol", "DatabaseInUseError",
  S(SV + "persistence/DatabaseMaintenance.ts", "export class DatabaseInUseError"))

# ---------------------------------------------------------------- apps/web
q("nlc-016", "nl-code",
  "web client helper: is the keyboard focus in a text field, looking inside web components' shadow DOM",
  S(WB + "lib/editableFocus.ts", "export function isEditableFocused"),
  S(WB + "lib/editableFocus.ts", "const EDITABLE_SELECTOR = [", g=1),
  S(WB + "components/files/ReadOnlySourcePreview.tsx", "function isEditableElement", g=1),
  notes="Other shadow-root focus walks exist in desktop/server browser code; not counted.")
q("nlc-017", "nl-code",
  "which hyperlinks inside a previewed .docx may be opened, refusing script and local-file schemes",
  S(WB + "components/files/office/links.ts", "export function externalUrl"),
  S(WB + "components/files/office/links.ts", "export function wordLink"),
  S(WB + "components/files/office/links.ts", "const schemes = new Set", 1))
q("nlc-018", "nl-code",
  "warn when the UI bundle is newer than the backend it talks to, comparing prerelease channel versions in full",
  S(WB + "versionSkew.ts", "export function resolveVersionMismatch"))
q("nli-004", "nl-ident",
  "where does getComposerReasoningStep keep the caret in place when stepping thinking effort",
  S(WB + "components/chat/composerProviderState.tsx", "export function getComposerReasoningStep"))
q("nlc-019", "nl-code",
  "detect the plain save keyboard shortcut (command on mac, control elsewhere, no other modifier keys)",
  S(WB + "components/workflows/WorkflowDefinitionEditor.logic.ts", "export const isSaveChord"))
q("nlc-020", "nl-code",
  "should cmd+z revert the last archive or delete even while a text input has focus",
  S(WB + "hooks/showThreadUndoNotice.ts", "export function threadUndoClaimsShortcut"),
  S(WB + "hooks/showThreadUndoNotice.ts", "export function releaseThreadUndoShortcut", g=1),
  S(WB + "hooks/showThreadUndoNotice.ts", "export function showThreadUndoNotice", g=1))
q("nlc-021", "nl-code",
  "how much of the model's answer is quoted when the user replies to it",
  S(WB + "lib/assistantTextSelection.ts", "export function captureAssistantMessageOpening"),
  S(WB + "lib/assistantTextSelection.ts", "const RESPONSE_OPENING_LENGTH = 300", 1))
q("nlc-022", "nl-code",
  "screen reader message when the left navigation panel is toggled, so repeated toggles are spoken every time",
  S(WB + "lib/accessibilityAnnouncements.ts", "export function announceSidebarVisibility"))
q("nlc-023", "nl-code",
  "keep notifications raised before the UI has mounted and replay them once a provider subscribes",
  S(WB + "components/ui/toast.tsx", "function createBufferedToastManager"))
q("nli-005", "nl-ident",
  "recallComposerMessage: how a previously sent message is put back into the input with its chips",
  S(WB + "components/chat/composerPromptHistory.ts", "export function recallComposerMessage"))
q("sym-007", "symbol", "settleAndAdvance",
  S(WB + "settleAndAdvance.ts", "export function settleAndAdvance"),
  S(WB + "settleAndAdvance.ts", "export function registerSettleAndAdvance", g=1))
q("nlc-024", "nl-code",
  "don't let a freshly arrived approval prompt grab the input while the person is still typing; wait until they pause",
  S(WB + "components/chat/composerTypingGuard.ts", "export function updateComposerTypingGuard"),
  S(WB + "components/chat/composerTypingGuard.ts", "export const COMPOSER_TYPING_IDLE_MS", 1),
  S(WB + "components/chat/useComposerTypingGuard.ts", "export function useComposerTypingGuard", g=1))
q("cfg-011", "config-error",
  "Couldn't load the changes",
  S(WB + "components/pullRequest/pullRequestDiffError.ts", "export function describePullRequestDiffError"))
q("sym-008", "symbol", "McpServerIconsProvider component",
  S(WB + "components/chat/McpServerIconsContext.tsx", "export function McpServerIconsProvider"))
q("nlc-025", "nl-code",
  "signal-strength style icon that shows how much permission a linked machine was granted",
  S(WB + "components/settings/EnvironmentsMapDetails.tsx", "export function AccessMeter"))
q("nlc-026", "nl-code",
  "when one view inside the open command menu replaces another, stop keystrokes from reaching the chat input behind it",
  S(WB + "components/CommandPaletteContent.tsx", "function claimFocusInOpenDialog"))
q("nlc-027", "nl-code",
  "the large overlay used for preferences and usage pages; a text drag that ends on the dimmed background must not close it",
  S(WB + "components/AppRouteModal.tsx", "export function AppRouteModal({"))
q("nlc-028", "nl-code",
  "tests for opening a file link the agent abbreviated to a trailing part of its path",
  S(WB + "workspaceBasenameLookup.test.ts", 'describe("chat file links an agent shortened"'),
  S("packages/client-runtime/src/workspaceBasenameLookup.ts", "export function pickWorkspaceLinkMatch", g=1))
q("nlc-029", "nl-code",
  "when saving a prompt for later, which pasted images are kept under the size budget and which are dropped by name",
  S(WB + "promptStashStore.ts", "export function partitionStashAttachments"),
  S(WB + "promptStashStore.test.ts", 'describe("partitionStashAttachments"', g=1))
q("nlc-030", "nl-code",
  "encode the key of a model choice so a provider id containing colons still decodes into the right parts",
  S(WB + "components/chat/modelPickerKeys.ts", "export function modelPickerModelKey"),
  S(WB + "components/chat/modelPickerKeys.ts", "export function parseModelPickerModelKey"))
q("nlc-031", "nl-code",
  "hide the agent's own command for wiping the session from the slash menu because our built-in one replaces it",
  S(WB + "components/chat/useComposerMenuItems.ts", "const visibleProviderSlashCommandItems = providerSlashCommandItems.filter("))
q("nli-006", "nl-ident",
  "withReplyReference: how the replied-to response card is put in front of the prompt",
  S(WB + "components/chat/useComposerSend.ts", "function withReplyReference"))
q("cfg-012", "config-error",
  "where does app.t3.codes route users to the nightly build based on a cookie",
  S("apps/web/vercel.ts", 55, 59),
  S("apps/web/vercel.ts", 36, 54, g=1),
  S("apps/web/vercel.ts", "function channelCookie"),
  S("apps/web/vercel.ts", "const HOSTED_WEB_CHANNEL_COOKIE =", 1, g=1),
  notes="Paraphrase of the t3code_web_channel cookie routing in the Vercel config.")
q("doc-001", "docs",
  "how do I update the forked markdown renderer tarball that the web app vendors",
  S("apps/web/deps/README.md", 1, 15))
q("cfg-013", "config-error",
  "which URL paths does the vite dev server forward to the backend, and which of them upgrade to websockets",
  S("apps/web/vite.config.ts", "proxy: Object.fromEntries(", ),
  S("packages/shared/src/devProxy.ts", "export const DEV_PROXIED_PATH_PREFIXES", 1),
  S("AGENTS.md", "3. **Baking in origins.**", 1, g=1))
q("xl-001", "cross-lang-misc",
  "android app links verification file with the signing certificate fingerprints",
  S("apps/web/public/.well-known/assetlinks.json", 1, 32),
  S("apps/web/public/.well-known/apple-app-site-association.json", 1, 14, g=1))
q("xl-002", "cross-lang-misc",
  "zig shim that passes bytes the wasm terminal wants to write back to the pty out to the host",
  S("apps/web/scripts/ghostty-write-pty.zig", 1, 5),
  S("apps/web/scripts/build-libghostty-wasm.sh", '"${SCRIPT_DIR}/ghostty-write-pty.zig" \\', 6, g=1))
q("xl-003", "cross-lang-misc",
  "bash script that downloads the pinned zig toolchain to build the terminal emulator for the browser",
  S("apps/web/scripts/build-libghostty-wasm.sh", "ensure_zig() {"),
  S("apps/web/scripts/build-libghostty-wasm.sh", 'GHOSTTY_ZIG_VERSION="${GHOSTTY_ZIG_VERSION:-0.17.0}"', 1))
q("cfg-014", "config-error",
  "web route /new that starts a thread from a shared link's prompt query parameter",
  S(WB + "routes/_chat.new.tsx", "function NewThreadLinkRoute"),
  S(WB + "routes/_chat.new.tsx", 'export const Route = createFileRoute("/_chat/new")'),
  S("packages/shared/src/promptLinks.ts", "export function parseNewThreadLink", g=1),
  S("packages/client-runtime/src/promptLinks.ts", "export function parseNewThreadLink", g=1))
q("nlc-032", "nl-code",
  "keep the previous agent list object when a refresh only changed the last-checked timestamp, to avoid re-renders",
  S(WB + "state/serverProviders.logic.ts", "export function reuseProvidersIgnoringCheckedAt"))
q("nlc-033", "nl-code",
  "has the sidebar data for every enabled machine arrived at least once, still waiting through the first couple of reconnect tries",
  S(WB + "state/shell.ts", "export const allEnvironmentShellsBootstrappedAtom"))
q("sym-009", "symbol", "liveShellEnvironmentIdsAtom",
  S(WB + "state/shell.ts", "export const liveShellEnvironmentIdsAtom"))

# ---------------------------------------------------------------- apps/mobile, apps/mobile-nitro
SOCKS_KT = MB + "modules/t3-preview-tunnel/android/src/main/java/expo/modules/t3previewtunnel/SocksListener.kt"
SOCKS_SW = MB + "modules/t3-preview-tunnel/ios/T3SocksListener.swift"
q("xl-004", "cross-lang-misc",
  "phone in-app browser: local proxy that carries localhost connections over a websocket to the remote machine",
  S(SOCKS_KT, "internal class SocksListener("),
  S(SOCKS_SW, "final class T3SocksListener {"),
  S("docs/internals/05_remote.md", "## Desktop previews tunnel loopback", g=1))
q("xl-005", "cross-lang-misc",
  "kotlin isLoopbak hostname chek in the socks proxy",
  S(SOCKS_KT, "private fun isLoopbackName"),
  S(SOCKS_SW, "private func isLoopbackName", g=1),
  notes="Deliberate typos (loopbak, chek).")
q("xl-006", "cross-lang-misc",
  "iPad hardware keyboard shortcuts: cmd+N new task, cmd+K palette, cmd+1..9 jump to thread",
  S(MB + "modules/t3-native-controls/ios/T3KeyboardCommandsModule.swift", "public override var keyCommands"))
q("nlc-034", "nl-code",
  "only list rows near the visible area get swipe gestures, and switching them waits until all fingers lift",
  S(MB + "src/features/home/swipe-row-activation.ts", "export function createSwipeRowActivation"))
q("nlc-035", "nl-code",
  "defer creating the native audio recording object until the user first taps the mic, because creating it slows app start",
  S(MB + "src/features/voice-input/lazyVoiceRecorder.ts", "export function createLazyVoiceRecorder"))
q("nli-007", "nl-ident",
  "how does parseAppLink in the nitro app map t3code:// and app.t3.codes URLs to screens",
  S(MN + "src/navigation/appLinks.ts", "export function parseAppLink"),
  S(MN + "src/navigation/appLinks.ts", "const APP_SCHEME =", 2, g=1))
q("xl-007", "cross-lang-misc",
  "swift: turn an svg into a png using Apple's private CoreSVG functions looked up with dlsym",
  S(MN + "Modules/T3UIKit/ios/SvgRasterizer.swift", "enum SvgRasterizer {"),
  S(MN + "Modules/T3UIKit/android/src/main/java/com/margelo/nitro/app/t3uikit/HybridT3UIKit.kt", "override fun rasterizeSvg(", g=1))
TF_MB = MB + "modules/t3-terminal/android/src/main/java/expo/modules/t3terminal/TerminalFrame.kt"
TF_MN = MN + "Modules/T3Terminal/android/src/main/java/com/margelo/nitro/app/t3terminal/TerminalFrame.kt"
q("xl-008", "cross-lang-misc",
  "binary screen snapshot passed from native code to kotlin for the android terminal: magic header, then colors and text per cell",
  S(TF_MB, "fun decode(bytes: ByteArray)"),
  S(TF_MN, "fun decode(bytes: ByteArray)"),
  S(MB + "modules/t3-terminal/android/src/main/cpp/t3_terminal_jni.cpp", "GhosttyBridge_nativeSnapshot(JNIEnv* env"),
  S(MN + "Modules/T3Terminal/android/src/main/cpp/T3TerminalJni.cpp", "GhosttyBridge_nativeSnapshot(JNIEnv* env"),
  notes="Two copies (apps/mobile and apps/mobile-nitro) of decoder and encoder.")
QR = MN + "Modules/T3UIKit/android/src/main/java/com/margelo/nitro/app/t3uikit/HybridQrScannerView.kt"
q("xl-009", "cross-lang-misc",
  "android qr scaner camera preview stays blank untill a forced layout pass",
  S(QR, "private val relayoutRunnable = Runnable {"),
  S(QR, "private fun relayoutPreview()"),
  S(QR, "override fun requestLayout()", g=1),
  notes="Deliberate typos (scaner, untill).")

# ---------------------------------------------------------------- symbols across packages / desktop / mobile / infra
sym("sym-010", "DesktopAppActivationBroker", "apps/desktop/src/app/DesktopAppActivationBroker.ts", "export class DesktopAppActivationBroker")
sym("sym-011", "where is resolveWorkspaceTabOrder defined", MB + "src/features/layout/workspace/workspace-tabs-state.ts", "export function resolveWorkspaceTabOrder")
q("sym-012", "symbol", "computeWordAltDiffRanges",
  S(MN + "src/features/review/reviewWordDiffs.ts", "export function computeWordAltDiffRanges"),
  S(MB + "src/features/review/reviewWordDiffs.ts", "export function computeWordAltDiffRanges"),
  notes="Defined identically in both mobile apps.")
q("sym-013", "symbol", "threadDragGapOffset function",
  S(MN + "src/features/home/threadDragGap.ts", "export function threadDragGapOffset"),
  S(MB + "src/features/threads/threadDragGap.ts", "export function threadDragGapOffset"))
sym("sym-014", "ManagedTunnelLimitExceeded error class", "infra/relay/src/environments/ManagedTunnelLimits.ts", "export class ManagedTunnelLimitExceeded")
sym("sym-015", "createDuoViewer", "packages/client-runtime/src/device/duoViewer.ts", "export function createDuoViewer")
sym("sym-016", "mergeBranchRefPages", "packages/client-runtime/src/state/vcsRef.ts", "export function mergeBranchRefPages")
sym("sym-017", "parseMaxDeliveryAge definition", "packages/client-runtime/src/scheduledTaskWebhook.ts", "export function parseMaxDeliveryAge")
sym("sym-018", "hasOnlyPairedSurrogates", "packages/contracts/src/threadMetadataMcp.ts", "export function hasOnlyPairedSurrogates")
q("sym-019", "symbol", "VcsDriverKind schema",
  S("packages/contracts/src/vcs.ts", "export const VcsDriverKind", 2))
sym("sym-020", "SecretProviderSlug", "packages/contracts/src/secretReference.ts", "export const SecretProviderSlug")
sym("sym-021", "isolateNotificationHandler", "packages/effect-acp/src/_internal/shared.ts", "export const isolateNotificationHandler")
q("sym-022", "symbol", "makeInMemoryStdio",
  S("packages/effect-acp/src/_internal/stdio.ts", "export const makeInMemoryStdio"),
  S("packages/effect-codex-app-server/src/_internal/stdio.ts", "export const makeInMemoryStdio"))
sym("sym-023", "AcpMcpOverAcpError", "packages/provider-acp/src/server/mcpOverAcpBridge.ts", "export class AcpMcpOverAcpError")
sym("sym-024", "CURSOR_ACCOUNT_TTL_MS constant", "packages/provider-cursor/src/server/accountCache.ts", "export const CURSOR_ACCOUNT_TTL_MS")
sym("sym-025", "FxDriver", "packages/provider-fx/src/server/driver.ts", "export const FxDriver:")
sym("sym-026", "museUsageToLimits", "packages/provider-muse/src/server/usageLimits.ts", "export function museUsageToLimits")
sym("sym-027", "OPENCODE_2_STILL_STOPPING", "packages/provider-opencode/src/server/v2/adapter.ts", "export const OPENCODE_2_STILL_STOPPING")
sym("sym-028", "SecretResolver service", "packages/secret-provider-core/src/server/SecretResolver.ts", "export class SecretResolver")
sym("sym-029", "resolveProjectFaviconColorScheme", "packages/shared/src/projectFaviconColorScheme.ts", "export function resolveProjectFaviconColorScheme")
sym("sym-030", "resolveMarkdownFileIcon", "packages/shared/src/markdownFileIcon.ts", "export function resolveMarkdownFileIcon")
sym("sym-031", "formatAzureDevOpsDiffCursor", "packages/source-control-azure-devops/src/server/azureDevOpsDiff.ts", "export function formatAzureDevOpsDiffCursor")
sym("sym-032", "rollupCheckStatuses", "packages/source-control-core/src/server/pullRequestChecks.ts", "export function rollupCheckStatuses")
sym("sym-033", "GH_PROCESS_CONCURRENCY", "packages/source-control-github/src/server/GitHubCredentials.ts", "export const GH_PROCESS_CONCURRENCY")
sym("sym-034", "GitHubAppAccess class", "packages/source-control-github/src/server/GitHubAppAccess.ts", "export class GitHubAppAccess")
sym("sym-035", "parseKnownHosts", "packages/ssh/src/config.ts", "export function parseKnownHosts")
sym("sym-036", "SshHostDiscoveryError", "packages/ssh/src/errors.ts", "export class SshHostDiscoveryError")
sym("sym-037", "fakePullRequestProvider", "packages/source-control-testing/src/fakeSourceControlDriver.ts", "export function fakePullRequestProvider")
sym("sym-038", "DesktopRendererHistory", "apps/desktop/src/telemetry/DesktopRendererHistory.ts", "export class DesktopRendererHistory")
sym("sym-039", "recordSummary in task cache", "infra/task-cache/src/Summary.ts", "export const recordSummary")

# ---------------------------------------------------------------- docs (markdown sections sampled with seed 5)
q("doc-002", "docs",
  "recording a launch video on iPhone: the on-screen keyboard keeps popping up while typing, what to do",
  S(".agents/skills/launch-video/SKILL.md", "### Mobile traps"))
q("doc-003", "docs",
  "when seeding test data, which sqlite file does the server really read and why do edits to the old one change nothing",
  S(".agents/skills/test-t3-app/references/sqlite-fixtures.md", "## Select the correct database"),
  S("AGENTS.md", "- **Test data:** Always copy in", 1, g=1))
q("doc-004", "docs",
  "what must be scrubbed before quoting a user's logs in a GitHub issue during triage",
  S(".github/triage/PLAYBOOK.md", "## 9. Redact"))
q("doc-005", "docs",
  "UI review rule: when is adding new global CSS acceptable instead of utility classes on the component",
  S(".macroscope/check-run-agents/ui-consistency.md", "## 2. Tailwind in the owning component"))
q("doc-006", "docs",
  "one-line install command for the t3 CLI on mac, linux and windows powershell",
  S("README.md", "### Command line"),
  S("docs/user/install.md", 9, 35))
q("doc-007", "docs",
  "is the wildcard Access-Control-Allow-Origin header on the environment API a security bug",
  S("SECURITY.md", "- `access-control-allow-origin: *` on the environment API", 2),
  S("SECURITY.md", "## Intended, not vulnerabilities", g=1))
q("doc-008", "docs",
  "how to make an EAS preview build of the phone app and which environment variables it needs",
  S(MB + "README.md", "## EAS Builds"))
q("doc-009", "docs",
  "rebuild the android terminal native library with 16 KB page size support",
  S(MB + "modules/t3-terminal/README.md", "## Rebuilding libghostty-vt for Android"),
  S(MB + "modules/t3-terminal/scripts/build-libghostty-android.sh", 1, 10, g=1))
q("doc-010", "docs",
  "provider integration guidelines: may we fake a permission mode by auto-approving requests when the agent lacks it",
  S("docs/internals/03_providers.md", "## Honest capabilities and permissions"))
q("doc-011", "docs",
  "can a scoped session read files outside the project folder, and do signed file links survive revocation",
  S("docs/internals/04_environment-auth.md", "## The environment is the filesystem boundary"),
  S("SECURITY.md", "- `filesystem:read` reads anything the server's OS user can read", 2, g=1))
q("doc-012", "docs",
  "how does a server update roll the database back if the new version's migrations fail",
  S("docs/internals/07_server-updates.md", "## Commit boundary and database rollback"))
q("doc-013", "docs",
  "conventions for repo scripts: how to parse command line arguments and guard the entry point",
  S("docs/internals/17_scripts.md", "## Rules"))
q("doc-014", "docs",
  "in the dev container where does the data directory point and why is node_modules empty on the host",
  S("docs/operations/01_devcontainer.md", "## State and caching"))
q("doc-015", "docs",
  "set up android push notifications for the relay with firebase",
  S("docs/operations/02_connect-setup.md", "## Android FCM push setup"))
q("doc-016", "docs",
  "why must the node engine version in the root package.json stay exact for releases",
  S("docs/operations/03_release.md", "- **Standalone CLI archives & Node pin:**", 1),
  S("docs/operations/03_release.md", "## Critical release invariants", g=1))
q("doc-017", "docs",
  "do I need my own subscription or API key, and does my code pass through T3 servers",
  S("docs/user/README.md", "## Prerequisites and expectations"),
  S("README.md", '## "Wait, what are you selling me?"', g=1))
q("doc-018", "docs",
  "how do I stash a draft prompt and bring it back later in the web app",
  S("docs/user/composer.md", "## Prompt stash"))
q("doc-019", "docs",
  "steps an agent follows to rebase my custom frontend fork onto the version of the app I have installed",
  S("docs/user/custom-frontends.md", "## Keep your fork up to date"))
q("doc-020", "docs",
  "codex readiness check times out on a slow machine, how do I raise the probe deadline",
  S("docs/user/install.md", "### Provider check timeouts"),
  S("docs/user/providers-codex.md", "If provider status checks time out on a slower machine", 1))
q("doc-021", "docs",
  "keyboard shortcut to cycle focus between sidebar, conversation and composer, and why it differs in a browser",
  S("docs/user/keyboard-focus.md", "## Move between workspace areas"))
q("doc-022", "docs",
  "drive threads from a shell script on the server without OAuth, and what exit code --wait returns",
  S("docs/user/outside-agents.md", "## Host scripts (`t3 thread`)"),
  S("docs/user/cli.md", "| `t3 thread`   |", 1, g=1))
q("doc-023", "docs",
  "use two Google accounts with antigravity; difference between disabling and signing out",
  S("docs/user/providers-antigravity.md", "## Multiple accounts and removal"))
q("doc-024", "docs",
  "after the rename from Cursor, which provider id and API key variable does Grok Build still use",
  S("docs/user/providers-grok.md", "## Upgrading"))
q("doc-025", "docs",
  "how does the app decide a laptop counts as a machine that is often offline",
  S("docs/user/remote-access.md", "### Machines that are often offline"),
  S("docs/internals/09_connection-runtime.md", "## Machines that are often offline"),
  S(SV + "cloud/alwaysOn.ts", "export function classifyAlwaysOn", g=1))
q("doc-026", "docs",
  "difference between subagents the provider spawns itself and ones started through delegation; can I chat with them",
  S("docs/user/subagents.md", "## Two kinds of subagents"))
q("doc-027", "docs",
  "can a cheap local text model write review guides, or does that need a coding agent",
  S("docs/user/text-generation.md", "## Limitations"))
q("doc-028", "docs",
  "snooze a thread until I wake it myself, and change the preset durations",
  S("docs/user/thread-sidebar.md", "### Snooze options"))
q("doc-029", "docs",
  "app won't start: run issue triage from a terminal and pick a specific agent",
  S("docs/user/triage.md", "## In a terminal"))
q("doc-030", "docs",
  "free the memory used by the downloaded speech-to-text model without deleting it",
  S("docs/user/voice-input.md", "## Set up a local transcription model"))
q("doc-031", "docs",
  "how much history is kept when importing past conversations from other agents on first run",
  S("docs/user/welcome-page.md", "### Import limits"))
q("doc-032", "docs",
  "how much should I run the model evals before a PR merges",
  S("evals/README.md", "## Cost"))
q("doc-033", "docs",
  "add a new case to the thread title eval",
  S("evals/thread-titles/README.md", "## Add a case"),
  S("evals/thread-titles/cases.ts", "export const threadTitleEvaluationCases", g=1))
q("doc-034", "docs",
  "run the workflow authoring eval on a variant of the skill and compare against a baseline run",
  S("evals/workflow-authoring/README.md", "## Run"))
q("doc-035", "docs",
  "how the Arch Linux package is published and how to validate a release locally",
  S("packaging/aur/README.md", "## Publishing"),
  S(".github/workflows/publish-aur.yml", 1, 10, g=1),
  S("packaging/aur/scripts/release.sh", 1, 10, g=1))

# Keep the evaluation set in the original order.
add_lookups()
