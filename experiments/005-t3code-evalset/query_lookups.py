from query_spans import MB, MN, SV, WB, S, q, sym


def add_lookups():
    # ---------------------------------------------------------------- non-TypeScript files, typos
    q("xl-010", "cross-lang-misc",
      "github action that closes issues waiting for reporter details after a week",
      S(".github/workflows/stale-needs-more-info.yml", 1, 31))
    q("xl-011", "cross-lang-misc",
      "workflow posting a PR comment after CI: why it checks out only the default branch and never runs fork code",
      S(".github/workflows/thread-transfer-report.yml", "# workflow_run has a write-capable token", 7),
      S(".github/workflows/thread-transfer-report.yml", "  publish:", g=1))
    q("cfg-015", "config-error",
      "install fails: pnpm-workspace patches a dependency that ships as a fork tarball",
      S(".pnpmfile.cjs", "function forkTarballPatches"),
      S(".pnpmfile.cjs", "    updateConfig(config) {"),
      S(MB + "deps/README.md", "Change a tarball in this directory through its fork", 1, g=1),
      S("apps/web/deps/README.md", "Change it through the fork, never with a pnpm patch", 1, g=1))
    q("xl-012", "cross-lang-misc",
      "pnpm hook that also installs linux x64 glibc binaries on windows because WSL shares node_modules",
      S(".pnpmfile.cjs", "    updateConfig(config) {"))
    q("xl-013", "cross-lang-misc",
      "bug report issue form: which fields does it ask for",
      S(".github/ISSUE_TEMPLATE/bug_report.yml", 1, 119))
    q("xl-014", "cross-lang-misc",
      "let the android app trust user-installed CA certificates and plain http connections",
      S(MB + "plugins/withAndroidNetworkSecurityConfig.cjs", 7, 16),
      S(MB + "plugins/withAndroidNetworkSecurityConfig.cjs", "function withNetworkSecurityConfigManifest", g=1),
      S(MB + "plugins/withAndroidNetworkSecurityConfig.cjs", "function withNetworkSecurityConfigResource", g=1))
    q("xl-015", "cross-lang-misc",
      "astro config for the marketing site: trailing slash policy and english without a locale prefix",
      S("apps/marketing/astro.config.mjs", "export default defineConfig({"))
    q("xl-016", "cross-lang-misc",
      "C test helper that forks a sleep child from a non-main thread and writes the thread id and child pid to a file",
      S(SV.replace("src/", "") + "scripts/acp-thread-spawn-helper.c", 1, 37))
    q("xl-017", "cross-lang-misc",
      "C helper that reads the Chrome cookie encryption password from the GNOME keyring through libsecret",
      S("native/browser-secret/main.c", "int main(int argc, char **argv) {"),
      S("native/browser-secret/main.c", "static const SecretSchema chromium_schema = {"),
      S("apps/desktop/src/preview/BrowserImport/ChromiumKeys.ts", "const readLinuxSecret = Effect.fn", g=1))
    q("xl-018", "cross-lang-misc",
      "rust: compress the window screenshot at a fast zlib level and retry at a higher one only when it exceeds the size cap",
      S("native/hyprland-snap-shot/src/capture.rs", "fn encode_png("),
      S("native/hyprland-snap-shot/src/capture.rs", "const MAX_PNG_BYTES", 1),
      S("apps/desktop/src/snapShot/linuxCaptureSession.ts", "const MAX_PNG_BYTES = 32 * 1024 * 1024;", 1, g=1))
    q("cfg-016", "config-error",
      "Window capture requires a native Hyprland session",
      S("native/hyprland-snap-shot/src/ipc.rs", "pub fn session_directory()"))
    q("xl-019", "cross-lang-misc",
      "hypr ipc sock req w/ 2s timeout and 4MiB reply cap",
      S("native/hyprland-snap-shot/src/ipc.rs", "pub fn request(command: &str)"),
      notes="Abbreviated query.")
    q("xl-020", "cross-lang-misc",
      "release build profile of the rust resource monitor crate (lto, abort on panic, strip)",
      S("native/resource-monitor/Cargo.toml", 20, 24),
      S("native/kde-snap-shot/Cargo.toml", 15, 19, g=1),
      S("native/hyprland-snap-shot/Cargo.toml", 27, 31, g=1))
    RM = "infra/relay/migrations/postgres/"
    q("xl-021", "cross-lang-misc",
      "sql migration creating the table that records which tunnel hostname and DNS record each environment was given",
      S(RM + "20260603035812_managed_endpoint_allocations/migration.sql", 1, 12),
      S("infra/relay/src/persistence/schema.ts", "export const relayManagedEndpointAllocations = pgTable(", g=1),
      notes="Drizzle snapshot.json files also contain the table; they are generated and not counted.")
    q("xl-022", "cross-lang-misc",
      "postgres migration adding the per-link flag to queue webhooks while the machine is offline",
      S(RM + "20261004061459_hold_webhooks_while_offline/migration.sql", 1, 1),
      S("infra/relay/src/persistence/schema.ts", 'holdWebhooksWhileOffline: boolean("hold_webhooks_while_offline")', 1, g=1))
    q("xl-023", "cross-lang-misc",
      "relay table tracking pending account deletion requests and retry attempts (sql)",
      S(RM + "20261124174410_account_deletions/migration.sql", 1, 5),
      S("infra/relay/src/persistence/schema.ts", "export const relayAccountDeletions = pgTable("))
    q("xl-024", "cross-lang-misc",
      "python script that safely unpacks an untrusted preview zip from a pull request, rejecting traversal, special files and case-folded duplicates",
      S(".github/scripts/stage-preview-bundle.py", "def stage_bundle("),
      S(".github/scripts/stage-preview-bundle.py", "MAX_ARCHIVE_BYTES = ", 3, g=1))
    q("cfg-017", "config-error",
      "ValueError: Unsafe preview path",
      S(".github/scripts/stage-preview-bundle.py", 'raise ValueError(f"Unsafe preview path', 1),
      S(".github/scripts/stage-preview-bundle.py", "def stage_bundle(", g=1))
    q("xl-025", "cross-lang-misc",
      "CI composite action that probes ubuntu package mirrors and fails over to the ones that answer",
      S(".github/actions/setup-apt-mirrors/action.yml", 1, 38))
    q("cfg-018", "config-error",
      "env variable that changes where the installer puts the t3 command",
      S("scripts/install.sh", 'bin_dir="${T3CODE_INSTALL_BIN_DIR:-$HOME/.local/bin}"', 1),
      S("scripts/install.ps1", "$binDir = if ($env:T3CODE_INSTALL_BIN_DIR)", 1),
      S("scripts/install.sh", "#   T3CODE_INSTALL_BIN_DIR", 1, g=1))
    q("xl-026", "cross-lang-misc",
      "install script: retry downloads with exponential backoff on 429 and 5xx but ignore Retry-After",
      S("scripts/install.sh", "backoff() {"),
      S("scripts/install.ps1", "function Wait-Retry("),
      S("scripts/install.sh", "download_retry() {", g=1))
    q("xl-027", "cross-lang-misc",
      "blender python script converting Apple usdz device models to glb with a checksum check",
      S("scripts/convert-device-model.py", 1, 22))

    # ---------------------------------------------------------------- apps/desktop
    DK = "apps/desktop/"
    q("cfg-019", "config-error",
      "which environment variables does the desktop app pass into the WSL server through WSLENV",
      S(DK + "src/backend/DesktopBackendConfiguration.ts", "const WSL_FORWARDED_ENV_NAMES = ["),
      S(DK + "src/backend/DesktopBackendConfiguration.ts", "const mergeWslEnv =", g=1))
    q("xl-028", "cross-lang-misc",
      "GNOME shell extension manifest for window snapshots: uuid and supported shell versions",
      S(DK + "gnome-extension/metadata.json", 1, 8))
    q("xl-029", "cross-lang-misc",
      "gnome extension js: look up the dbus caller's process id before taking a snapshot of the focused window",
      S(DK + "gnome-extension/extension.js", "function busIdentity("),
      S(DK + "gnome-extension/extension.js", "const getProcessId =", 1),
      S(DK + "gnome-extension/extension.js", "function takeSnapshot(animate)", g=1))
    q("nli-008", "nl-ident",
      "how does resolveLinuxPasswordStoreSwitch pick the electron password store on linux desktops",
      S(DK + "src/linuxSecretStorage.ts", "export function resolveLinuxPasswordStoreSwitch"),
      S(DK + "src/linuxSecretStorage.ts", "function electronSelectsProtectedBackend", g=1))
    q("nli-009", "nl-ident",
      "mergeLegacyLocalStorage: what happens to drafts and stashed prompts saved under the old origin",
      S(DK + "src/legacyLocalStorageMerge.ts", "export function mergeLegacyLocalStorage"),
      S(DK + "src/legacyLocalStorageMerge.ts", "function mergeValue(", g=1))

    # ---------------------------------------------------------------- nl-ident across packages / infra / scripts
    CR = "packages/client-runtime/src/"
    q("nli-010", "nl-ident", "isPreviewTunnelName: why stage pr-4 does not match tunnels of pr-42",
      S("infra/relay/src/previewStages.ts", "export function isPreviewTunnelName"))
    q("nli-011", "nl-ident", "what does countedAllocations count toward a user's managed tunnel limit",
      S("infra/relay/src/environments/ManagedTunnelLimits.ts", "export const countedAllocations"))
    q("nli-012", "nl-ident", "when is undoing a snooze treated as already expired (isExpiredSnoozeRestoreFailure)",
      S(CR + "state/threadUndo.ts", "export function isExpiredSnoozeRestoreFailure"))
    q("nli-013", "nl-ident", "mergeIssueListPage how are a new page of issues merged with rows already shown",
      S(CR + "state/issues.ts", "export function mergeIssueListPage"),
      S(CR + "state/issues.ts", "export function issueEntryKey", g=1))
    q("nli-014", "nl-ident", "applyCommandOutputFrame replace vs append frames for streamed command output",
      S(CR + "state/commandOutput.ts", "export function applyCommandOutputFrame"))
    q("nli-015", "nl-ident", "formatFilePathForClipboard windows backslashes when the host is windows",
      S(CR + "mediaActions.ts", "export function formatFilePathForClipboard"))
    q("nli-016", "nl-ident", "appendPullRequestAgentPrompt replaces the prompt a previous PR helper added",
      S(CR + "pullRequestAgentTasks.ts", "export function appendPullRequestAgentPrompt"))
    q("nli-017", "nl-ident", "how does withRecordIdTable expand the ids table when decoding snapshots",
      S("packages/contracts/src/orchestrationV2IdTable.ts", "export const withRecordIdTable"))
    q("nlc-036", "nl-code",
      "pick the one useful error line out of a crashed node child's output, skipping the source snippet and stack frames",
      S("packages/effect-codex-app-server/src/_internal/stdio.ts", "export const stderrExcerpt"))
    q("nli-018", "nl-ident", "adfToMarkdown: converting Jira description documents to markdown",
      S("packages/issue-tracker-jira/src/server/adf.ts", "export function adfToMarkdown"))
    q("nli-019", "nl-ident", "siteOrigin in the Jira api: what site names are accepted and why https only",
      S("packages/issue-tracker-jira/src/server/JiraApi.ts", "export function siteOrigin"))
    q("nli-020", "nl-ident", "mergeAcpChangedPaths when does the set of edited files become unknown",
      S("packages/provider-acp/src/server/clientPolicy.ts", "export function mergeAcpChangedPaths"))
    q("nli-021", "nl-ident", "expandHomePath for provider binary paths that start with ~",
      S("packages/provider-core/src/server/pathExpansion.ts", "export function expandHomePath"),
      S("packages/ssh/src/config.ts", "function expandHomePath(input: string", g=1))
    q("nli-022", "nl-ident", "cursorFetchRange: which slice of cursor usage history is fetched next",
      S("packages/provider-cursor/src/server/accountCache.ts", "export function cursorFetchRange"))
    q("nli-023", "nl-ident", "kiroAuthFromWhoami parsing whoami json to tell signed in from signed out",
      S("packages/provider-kiro/src/server/status.ts", "export function kiroAuthFromWhoami"))
    q("nli-024", "nl-ident", "isMuseUsageLimitFailure detecting 429 quota refusals",
      S("packages/provider-muse/src/server/usageLimits.ts", "export function isMuseUsageLimitFailure"))
    q("nlc-037", "nl-code",
      "collapse CI results that repeat across reruns, keeping the newest one per workflow and job name",
      S("packages/source-control-core/src/server/pullRequestChecks.ts", "export function dedupeChecks"))
    q("nlc-038", "nl-code",
      "remove variables injected by the portable linux app bundle before spawning child commands, so they resolve against the user's system",
      S("packages/shared/src/appImageRuntimeEnv.ts", "export function stripAppImageRuntimeEnv"),
      S("packages/shared/src/appImageRuntimeEnv.ts", "const APPIMAGE_RUNTIME_ENV_KEYS", 1, g=1))
    q("nlc-039", "nl-code",
      "95% confidence interval for the change in medians between two perf runs, reproducible across reruns",
      S("scripts/metrics/core/report.ts", "export function bootstrapMedianDifference"))
    q("nlc-040", "nl-code",
      "default RAM cap for the local development server: half of memory, never above 16 GiB",
      S("scripts/lib/dev-memory-limit.ts", "export const defaultDevMemoryLimitBytes", 2),
      S("scripts/lib/dev-memory-limit.ts", "export class DevRunnerMemoryLimitError", g=1))
    q("nli-025", "nl-ident", "classifyChangedFile how are generated, mock, test and docs files told apart in a PR",
      S("packages/shared/src/changedFileKind.ts", "export function classifyChangedFile"))
    q("nli-026", "nl-ident", "applyThreadToolOverrides: per-thread MCP server and skill toggles over settings",
      S("packages/shared/src/agentTools.ts", "export function applyThreadToolOverrides"))
    q("nli-027", "nl-ident", "primaryRemoteUrl parsing git remote -v for the azure cli",
      S("packages/source-control-azure-devops/src/server/AzureDevOpsCli.ts", "export function primaryRemoteUrl"))
    q("nli-028", "nl-ident", "why does isGitHubHost only accept a bare hostname",
      S("packages/source-control-github/src/server/GitHubCredentials.ts", "export function isGitHubHost"),
      S("packages/source-control-github/src/server/GitHubCredentials.ts", "const HOSTNAME =", 2, g=1))
    q("nli-029", "nl-ident", "controlMasterArgs ssh options for the shared connection",
      S("packages/ssh/src/command.ts", "export function controlMasterArgs"))
    q("nli-030", "nl-ident", "isSshAgentSigningFailure which agent errors are detected",
      S("packages/ssh/src/auth.ts", "export function isSshAgentSigningFailure"))
    q("nli-031", "nl-ident", "isPlatformNoise: which mobile accessibility audit findings are ignored on iOS",
      S("scripts/mobile-audit/diff.ts", "export function isPlatformNoise"))

    # ---------------------------------------------------------------- lint rules and more config / error lookups
    OX = "oxlint-plugin-t3code/rules/"
    q("cfg-020", "config-error",
      "No em dashes in product copy. Use a period, comma, colon, or parentheses instead.",
      S(OX + "no-em-dash-copy.ts", "const MESSAGE =", 1),
      S(OX + "no-em-dash-copy.ts", "export default defineRule({", g=1),
      S("vite.config.ts", 'rules: { "t3code/no-em-dash-copy": "error" },', 1, g=1))
    q("cfg-021", "config-error",
      "lint: Hermes does not implement Array#toSorted",
      S(OX + "no-hermes-unsupported-apis.ts", "const UNSUPPORTED_METHODS = new Map(["),
      S("vite.config.ts", 'rules: { "t3code/no-hermes-unsupported-apis": "error" },', 1, g=1))
    q("cfg-022", "config-error",
      "lint error telling me to remove useMemo because the compiler already caches the file",
      S(OX + "no-manual-memo.ts", "message: `Drop ${name}: the React Compiler memoizes this file.", 1),
      S(OX + "no-manual-memo.ts", "CallExpression(node) {", g=1),
      notes="Paraphrased lint message of t3code/no-manual-memo.")
    q("cfg-023", "config-error",
      "settings row description too long, keep it at 200 characters",
      S(OX + "max-settings-description-length.ts", "const MESSAGE = (length: number) =>", 2),
      S(OX + "max-settings-description-length.ts", "const MAX_LENGTH = 200;", 1))
    q("cfg-024", "config-error",
      "route /api/hooks/:hookId/:token",
      S("packages/contracts/src/environmentHttp.ts", 'const WEBHOOK_PATH = "/api/hooks/:hookId/:token";', 1),
      S("packages/contracts/src/environmentHttp.ts", 'class EnvironmentWebhooksHttpApi extends HttpApiGroup.make("webhooks")'),
      S(SV + "scheduledTasks/webhookRoute.ts", "export const layer = HttpApiBuilder.group(", g=1))
    q("cfg-025", "config-error",
      "where is the /.well-known/t3/environment descriptor endpoint declared and served",
      S("packages/contracts/src/environmentHttp.ts", 'HttpApiEndpoint.get("descriptor", "/.well-known/t3/environment"', 3),
      S(SV + "http.ts", "export const layerServerEnvironmentHttpApi = HttpApiBuilder.group("))
    q("cfg-026", "config-error",
      "websocket path for streaming microphone audio to the server",
      S("packages/contracts/src/speech.ts", 'export const SPEECH_STREAM_PATH = "/ws/voice";', 1),
      S(SV + "speech/stream.ts", "return HttpRouter.add(", g=1),
      notes="Paraphrased; the path is /ws/voice.")
    q("cfg-027", "config-error",
      "POST /api/observability/v1/traces proxy route",
      S(SV + "http.ts", "export const layerOtlpTracesProxyRoute = HttpRouter.add("),
      S(SV + "http.ts", 'const OTLP_TRACES_PROXY_PATH = "/api/observability/v1/traces";', 1))

    # ---------------------------------------------------------------- docs answered by long comments
    q("doc-036", "docs",
      "what does the fast pre-push check run, and what flags does it take",
      S("scripts/check-changed.ts", 2, 22),
      S("docs/operations/00_development.md", "- `vp run check:changed`", 1, g=1),
      S("AGENTS.md", "- Before you push, run `vp run check:changed`.", 1, g=1))
    q("doc-037", "docs",
      "why does the WSL backend health probe exit with code 3",
      S(DK + "src/wsl/DesktopWslEnvironment.ts", "// The WSL Node can't read inside app.asar", 10))
    q("doc-038", "docs",
      "what happens to an MCP server's sign-in grant when an agent changes or removes its address",
      S(SV + "mcpApps/McpSignIn.ts", "* Saves one of the environment's servers for an agent", 5),
      S(SV + "mcpApps/McpSignIn.ts", "* After an agent saves one of the environment's servers", 3, g=1))
    q("doc-039", "docs",
      "how is the workflows list ordered, and which skipped runs are hidden from it",
      S(CR + "workflows.ts", 165, 174),
      S(CR + "workflows.ts", "export function listedWorkflowRuns", g=1))
    q("doc-040", "docs",
      "how do I regenerate translation catalogs after wrapping new UI strings, including the nitro app",
      S("docs/internals/14_i18n.md", "## Regenerating catalogs"))

    # ---------------------------------------------------------------- more nl-ident (mobile, client-runtime)
    q("nli-032", "nl-ident",
      "resolveNitroApplicationActiveWakeup: brief app switch vs long suspension when returning to foreground",
      S(MN + "src/connection/appStateWakeups.ts", "export function resolveNitroApplicationActiveWakeup"),
      S(MN + "src/connection/appStateWakeups.ts", "export const NITRO_LONG_BACKGROUND_AFTER_MS", 1, g=1),
      S(MB + "src/connection/app-state-wakeups.ts", "export function mobileApplicationActiveWakeup", g=1))
    q("nli-033", "nl-ident",
      "useTerminalExitNavigation where to go when a shell exits in the nitro app",
      S(MN + "src/features/terminal/useTerminalExitNavigation.ts", "export function useTerminalExitNavigation"))
    q("nli-034", "nl-ident",
      "resolveWorktreeSetupSnapshot ignoring replayed older values during worktree setup",
      S(MN + "src/features/thread/worktreeSetupState.ts", "export function resolveWorktreeSetupSnapshot"))
    q("nli-035", "nl-ident",
      "why yieldToHostTimer uses setTimeout instead of setImmediate",
      S(CR + "platform/hostYield.ts", "export const yieldToHostTimer"))
    q("nli-036", "nl-ident",
      "resolveLinkedThreadOpen: open a thread directly or through the linked environment",
      S(CR + "linkedThread.ts", "export function resolveLinkedThreadOpen"))
    q("nli-037", "nl-ident",
      "issueAssigneeSearchView stale search results in the assignee picker",
      S(CR + "issueSelection.ts", "export function issueAssigneeSearchView"))
    q("nli-038", "nl-ident",
      "threadDevicePreviews matching device sessions to a thread across hosts",
      S(MB + "src/features/devices/threadDevicePreviews.ts", "export function threadDevicePreviews"))
    q("nli-039", "nl-ident",
      "resolveProviderOptionDescriptors on mobile for model option pickers",
      S(MB + "src/lib/providerOptions.ts", "export function resolveProviderOptionDescriptors"))
    q("nli-040", "nl-ident",
      "RpcSessionFactory make: how the client websocket rpc session is built",
      S(CR + "rpc/session.ts", 'export const make = Effect.fn("RpcSessionFactory.make")'))

    # ---------------------------------------------------------------- more config / env / flags / messages
    q("cfg-028", "config-error",
      "turn off Apple push so the relay can run for android only",
      S("infra/relay/src/worker.ts", 'const apnsEnabled = yield* Config.Boolean("APNS_ENABLED")', 10),
      S("infra/relay/.env.example", "# Apple Push Notification service (required unless APNS_ENABLED=false)", 2, g=1),
      S("docs/operations/02_connect-setup.md", "3. Enable the FCM API", 1, g=1))
    q("cfg-029", "config-error",
      "where does the relay read the firebase service account secret for android pushes",
      S("infra/relay/src/worker.ts", "const fcmServiceAccount = Option.getOrUndefined(", 6),
      S("infra/relay/.env.example", "# FCM_SERVICE_ACCOUNT={...}", 1, g=1),
      S("docs/operations/02_connect-setup.md", "3. Enable the FCM API", 1, g=1),
      notes="Paraphrased; FCM_SERVICE_ACCOUNT.")
    q("cfg-030", "config-error",
      "env variable that switches the phone app's OTA runtime version between app version and native fingerprint",
      S(MB + "app.config.ts", "const runtimeVersionPolicy =", 3),
      S(MB + "eas.json", '"MOBILE_VERSION_POLICY": "fingerprint"', 1, g=1),
      S("scripts/mobile-native-client.ts", 'MOBILE_VERSION_POLICY: "appVersion"', 1, g=1),
      S(MB + "README.md", "The development variant uses `appVersion`", 1, g=1))
    q("cfg-031", "config-error",
      "format of the T3CODE_FEATURE_FLAGS variable and which flags it supports",
      S("packages/shared/src/FeatureFlags.ts", 'const VARIABLE = "T3CODE_FEATURE_FLAGS";', 1),
      S("packages/shared/src/FeatureFlags.ts", "const config = Config.all({"),
      S("packages/shared/src/FeatureFlags.ts", "function parseList(", g=1))
    q("cfg-032", "config-error",
      "\"This link has no prompt.\"",
      S("packages/shared/src/promptLinks.ts", 'case "missing-prompt":', 2),
      S("packages/shared/src/promptLinksCopy.ts", 'case "missing-prompt":', 2),
      notes="Translation catalogs (i18n/translations/*.json) also contain the string; excluded as generated.")
    q("cfg-033", "config-error",
      "Paste the complete redirect URL from the Google sign-in page",
      S(SV + "provider/antigravityCallback.ts", "Paste the complete redirect URL", 1),
      S(SV + "provider/antigravityCallback.ts", "export const validateAntigravityCallbackUrl", g=1))
    q("cfg-034", "config-error",
      "env variable telling the pi extension whether browser tools are available",
      S("packages/provider-pi/src/server/mcpExtensionSource.ts", 'export const T3_MCP_BROWSER_TOOLS_ENV = "T3_MCP_BROWSER_TOOLS";', 1),
      S("packages/provider-pi/src/server/mcpInjection.ts", "[T3_MCP_BROWSER_TOOLS_ENV]:", 2, g=1))
    q("cfg-035", "config-error",
      "--log-ws-events",
      S(SV + "cli/config.ts", 'const logWebSocketEventsFlag = Flag.Boolean("log-websocket-events")'),
      S(SV + "cli/config.ts", 'logWebSocketEvents: Config.Boolean("T3CODE_LOG_WS_EVENTS")', g=1),
      notes="Alias of --log-websocket-events.")
    q("cfg-036", "config-error",
      "server flag to read one-time bootstrap secrets from a file descriptor",
      S(SV + "cli/config.ts", 'const bootstrapFdFlag = Flag.Int("bootstrap-fd")'),
      S(SV + "cli/config.ts", 'bootstrapFd: Config.Int("T3CODE_BOOTSTRAP_FD")', g=1),
      notes="Paraphrased; --bootstrap-fd.")
    q("cfg-037", "config-error",
      "the dev server used too much RAM and swap, over its limit, so it was stopped",
      S("scripts/lib/dev-memory-limit.ts", "export class DevRunnerMemoryLimitError"))
    q("cfg-038", "config-error",
      "Version mismatch. Try syncing the client and server to the same T3 Code version.",
      S(WB + "versionSkew.ts", "export function resolveVersionMismatch"))
    q("cfg-039", "config-error",
      "project file setting that checks out only part of the repository in new worktrees",
      S("packages/contracts/src/t3ProjectFile.ts", "  worktreeSparsePatternsPath: Schema.optionalKey("),
      S("docs/user/t3-json.md", "| `worktreeSparsePatternsPath` |", 1),
      S(SV + "vcs/GitVcsDriverCore.ts", "if (file.worktreeSparsePatternsPath === undefined) return null;", 1, g=1))
    q("cfg-040", "config-error",
      "t3.json script option that runs every time a thread settles",
      S("packages/contracts/src/t3ProjectFile.ts", "  runOnSettle: Schema.optionalKey("),
      S("docs/user/t3-json.md", "| `runOnSettle`         |", 1),
      notes="Paraphrased; runOnSettle.")

    # ---------------------------------------------------------------- more non-TypeScript
    q("xl-030", "cross-lang-misc",
      "graphql query: can the viewer push to each stacked PR's head branch, including fork maintainer edits",
      S("packages/source-control-github/src/server/stackActions.graphql", 1, 13),
      S("packages/source-control-github/src/server/githubStackActions.ts", "const resolver = GraphQLResolver.aliased(client.PullRequestBranchA", 1, g=1),
      notes="The generated stackActions.graphql.ts is excluded.")
    q("xl-031", "cross-lang-misc",
      "linear graphql mutations to add and remove an emoji reaction",
      S("packages/issue-tracker-linear/src/server/LinearApi.graphql", "mutation T3ReactionCreate("),
      S("packages/issue-tracker-linear/src/server/LinearApi.graphql", "mutation T3ReactionDelete("))
    q("xl-032", "cross-lang-misc",
      "pnpm workspace yaml: which dependencies are allowed to run install scripts",
      S("pnpm-workspace.yaml", "allowBuilds:"))
    q("xl-033", "cross-lang-misc",
      "remote task cache endpoint config file",
      S(".task-cache.json", 1, 3))
    q("xl-034", "cross-lang-misc",
      "iOS permission prompt texts for camera, microphone and local network",
      S(MN + "ios/ReactNitro/Info.plist", 29, 36),
      S(MB + "app.config.ts", "NSLocalNetworkUsageDescription:", 2))
    q("xl-035", "cross-lang-misc",
      "c++ test comparing the fast utf16 to utf8 conversion with a slow reference implementation",
      S(MB + "modules/t3-highlights/tests/utf16-to-utf8.cpp", 1, 94),
      S(MB + "modules/t3-highlights/cpp/Utf16ToUtf8.cpp", "void appendUtf16AsUtf8(", g=1))
    q("xl-036", "cross-lang-misc",
      "KWin QML overlay that animates the captured window flying into the app",
      S("native/kde-snap-shot/src/feedback.qml", 8, 198))
    VK = MN + "Modules/T3Voice/android/src/main/java/com/margelo/nitro/app/t3voice/HybridT3Voice.kt"
    q("xl-037", "cross-lang-misc",
      "android: is offline on-device speech recognition available, with a deadline because the service may never answer",
      S(VK, "override fun hasOnDeviceSpeech()"),
      S(VK, "private suspend fun probeOnDeviceSpeech("),
      S(MN + "Modules/T3Voice/ios/HybridT3Voice.swift", "func hasOnDeviceSpeech()", g=1))
    q("xl-038", "cross-lang-misc",
      "nitrogen module config for the voice native module (c++ namespace, android lib name)",
      S(MN + "Modules/T3Voice/nitro.json", 1, 12))
    q("xl-039", "cross-lang-misc",
      "why must mobile production builds run on linux CI and never from a mac laptop",
      S(".github/workflows/mobile-eas-production.yml", 3, 21))
    q("xl-040", "cross-lang-misc",
      "retro page css varibles for the silver, pink and navy colours",
      S("apps/marketing/src/styles/retro.css", ":root {"),
      notes="Deliberate typo (varibles).")
    sym("sym-040", "PREVIEW_ZOOM_LEVELS", "packages/contracts/src/preview.ts", "export const PREVIEW_ZOOM_LEVELS")
