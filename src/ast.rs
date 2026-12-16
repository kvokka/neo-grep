//! Structural search: ast-grep's own library crates, run only on the files that can match.

use std::collections::{HashMap, HashSet};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};

use anyhow::{Context, Result};
use ast_grep_config::{CombinedScan, GlobalRules, RuleCollection, RuleConfig, Severity, from_yaml_string};
use ast_grep_core::meta_var::MetaVariable;
use ast_grep_core::tree_sitter::StrDoc;
use ast_grep_core::{MatchStrictness, Node, NodeMatch, Pattern};
use ast_grep_language::{Language, LanguageExt, SupportLang};
use ignore::WalkState;
use ignore::types::{Types, TypesBuilder};
use serde_json::{Value, json};

use crate::astquery::Prefilter;
use crate::scope::{Scope, Target, par_targets, trace};

type Doc = StrDoc<SupportLang>;

/// The commands and flags keep ast-grep's names and meaning.
#[derive(clap::Args)]
#[command(args_conflicts_with_subcommands = true, subcommand_negates_reqs = true)]
pub struct AstArgs {
    #[command(subcommand)]
    command: Option<AstCommand>,
    #[command(flatten)]
    run: RunArgs,
}

#[derive(clap::Subcommand)]
enum AstCommand {
    /// Search with one pattern (the default)
    Run(RunArgs),
    /// Search with YAML rules
    Scan(ScanArgs),
}

#[derive(clap::Args)]
struct RunArgs {
    /// The code to look for; `$A` stands for one node, `$$$` for any number of them
    // An `Option` only because clap builds this for a subcommand too, where the short form has no pattern.
    #[arg(short, long, required = true)]
    pattern: Option<String>,
    /// The language of the pattern; without it, the pattern is tried in the language of each file
    #[arg(short, long)]
    lang: Option<SupportLang>,
    /// Match only the node of this kind in the pattern: the rest of it is context for the parser
    #[arg(long, value_name = "KIND")]
    selector: Option<String>,
    /// How much of the code the pattern must match: cst, smart (the default), ast, relaxed, signature or template
    #[arg(long)]
    strictness: Option<MatchStrictness>,
    /// Lines of context after a match
    #[arg(short = 'A', long, default_value_t = 0, conflicts_with = "context")]
    after: usize,
    /// Lines of context before a match
    #[arg(short = 'B', long, default_value_t = 0, conflicts_with = "context")]
    before: usize,
    /// Lines of context around a match
    #[arg(short = 'C', long, default_value_t = 0)]
    context: usize,
    #[command(flatten)]
    common: CommonArgs,
}

#[derive(clap::Args)]
struct ScanArgs {
    /// A YAML file with one rule or more
    #[arg(short, long, value_name = "FILE")]
    rule: Option<PathBuf>,
    /// The text of the rules, separated by `---`
    #[arg(long, required_unless_present = "rule", conflicts_with = "rule")]
    inline_rules: Option<String>,
    #[command(flatten)]
    common: CommonArgs,
}

#[derive(clap::Args)]
struct CommonArgs {
    /// Print the matches as JSON Lines, in ast-grep's format
    #[arg(long, require_equals = true)]
    json: Option<JsonStyle>,
    /// Files and directories to search
    paths: Vec<PathBuf>,
    #[command(flatten)]
    scope: Scope,
}

#[derive(Clone, clap::ValueEnum)]
enum JsonStyle {
    Stream,
}

impl RunArgs {
    fn pattern(&self, lang: SupportLang) -> Result<Pattern> {
        let text = self.pattern.as_deref().context("no pattern given")?;
        let pattern = match &self.selector {
            Some(selector) => Pattern::contextual(text, selector, lang),
            None => Pattern::try_new(text, lang),
        };
        let pattern = pattern.context("invalid pattern")?;
        Ok(pattern.with_strictness(self.strictness.clone().unwrap_or(MatchStrictness::Smart)))
    }

    fn context(&self) -> (usize, usize) {
        (self.before.max(self.context), self.after.max(self.context))
    }
}

/// Exit codes follow ast-grep: 0 = match (or a finished scan), 1 = no match (or a match of a rule with the severity
/// `error`), 8 = invalid pattern or rule.
pub fn run(args: &AstArgs) -> ExitCode {
    trace("start");
    let (query, common, context) = match &args.command {
        Some(AstCommand::Scan(scan)) => (Query::scan(scan), &scan.common, (0, 0)),
        Some(AstCommand::Run(run)) => (Query::run(run), &run.common, run.context()),
        None => (Query::run(&args.run), &args.run.common, args.run.context()),
    };
    let query = match query {
        Ok(query) => query,
        Err(err) => {
            eprintln!("ng: {err:#}");
            return ExitCode::from(8);
        }
    };
    trace("compile");
    match search(&query, common, context) {
        Ok(found) => query.exit_code(found),
        Err(err) => {
            eprintln!("ng: {err:#}");
            ExitCode::from(2)
        }
    }
}

struct Query {
    kind: QueryKind,
    /// The languages of the files to search, each with the condition that its files must meet.
    files: HashMap<SupportLang, Prefilter>,
    /// The file types of a search in given languages. ast-grep then also reads the hidden files of these types.
    types: Types,
    /// The pattern for the given language has a syntax error, which ast-grep reports with a warning only.
    broken_pattern: bool,
}

enum QueryKind {
    /// The pattern in each language that it is searched in.
    Run(HashMap<SupportLang, Pattern>),
    Scan {
        rules: RuleCollection<SupportLang>,
        /// The directory that `files` and `ignores` of a rule are relative to.
        base: PathBuf,
    },
}

impl Query {
    fn run(args: &RunArgs) -> Result<Self> {
        let mut patterns = HashMap::new();
        let mut files = HashMap::new();
        if let Some(lang) = args.lang {
            patterns.insert(lang, args.pattern(lang)?);
        } else {
            let langs = SupportLang::all_langs().iter();
            patterns.extend(langs.filter_map(|&lang| Some((lang, args.pattern(lang).ok()?))));
        }
        for &lang in SupportLang::all_langs() {
            // With no language given, ast-grep skips the files whose own language cannot parse the pattern.
            let embedded = embedded_langs(lang);
            if patterns.contains_key(&lang) || args.lang.is_some_and(|lang| embedded.contains(&lang)) {
                let parts = std::iter::once(lang).chain(embedded).filter_map(|lang| {
                    let pattern = patterns.get(&lang)?;
                    let fixed = Prefilter::literal(&pattern.fixed_string());
                    Some(Prefilter::and(vec![Prefilter::pattern(pattern, lang), fixed]))
                });
                files.insert(lang, Prefilter::or(parts.collect()));
            }
        }
        let broken_pattern = args.lang.is_some_and(|lang| patterns[&lang].has_error());
        let types = if args.lang.is_some() { file_types(&files)? } else { Types::empty() };
        Ok(Self { types, broken_pattern, ..Self::new(QueryKind::Run(patterns), files) })
    }

    fn scan(args: &ScanArgs) -> Result<Self> {
        let mut base = std::env::current_dir()?;
        let yaml = match &args.rule {
            Some(file) => std::fs::read_to_string(file).with_context(|| file.display().to_string())?,
            None => args.inline_rules.clone().unwrap_or_default(),
        };
        let mut rules: Vec<RuleConfig<SupportLang>> =
            from_yaml_string(&yaml, &GlobalRules::default()).context("invalid rule")?;
        if let Some(file) = &args.rule {
            // A bare file name has the parent "", which does not resolve: the current directory is right.
            base = file.parent().and_then(|dir| dir.canonicalize().ok()).unwrap_or(base);
            // ast-grep names a rule without an id after its file.
            let (name, is_one) = (file.file_stem().unwrap_or_default().to_string_lossy(), rules.len() == 1);
            for (i, rule) in rules.iter_mut().enumerate().filter(|(_, rule)| rule.id.is_empty()) {
                rule.id = if is_one { name.to_string() } else { format!("{name}-{i}") };
            }
        }
        let prefilters: Vec<_> =
            rules.iter().map(|rule| (rule.language, Prefilter::rule(&rule.core.rule, rule.language))).collect();
        let mut files = HashMap::new();
        for &lang in SupportLang::all_langs() {
            let langs: HashSet<_> = std::iter::once(lang).chain(embedded_langs(lang)).collect();
            let parts: Vec<_> =
                prefilters.iter().filter(|(lang, _)| langs.contains(lang)).map(|(_, p)| p.clone()).collect();
            if !parts.is_empty() {
                files.insert(lang, Prefilter::or(parts));
            }
        }
        let rules = RuleCollection::try_new(rules).context("invalid glob in a rule")?;
        let types = file_types(&files)?;
        Ok(Self { types, ..Self::new(QueryKind::Scan { rules, base }, files) })
    }

    fn new(kind: QueryKind, mut files: HashMap<SupportLang, Prefilter>) -> Self {
        if no_prefilter() {
            for prefilter in files.values_mut() {
                *prefilter = Prefilter::ALL;
            }
        }
        Self { kind, files, types: Types::empty(), broken_pattern: false }
    }

    fn exit_code(&self, found: Found) -> ExitCode {
        ExitCode::from(match &self.kind {
            QueryKind::Scan { .. } => u8::from(found.errors),
            QueryKind::Run(_) if !found.any && self.broken_pattern => {
                eprintln!("ng: the pattern has a syntax error and matches nothing");
                0
            }
            QueryKind::Run(_) => u8::from(!found.any),
        })
    }

    /// Calls `emit` for every match in the file, in ast-grep's order.
    fn search(
        &self,
        path: &str,
        lang: SupportLang,
        content: &str,
        mut emit: impl FnMut(&NodeMatch<Doc>, Option<&RuleConfig<SupportLang>>),
    ) {
        let root = lang.ast_grep(content);
        let injected = root.get_injections(|name| name.parse().ok());
        match &self.kind {
            QueryKind::Run(patterns) => {
                for doc in std::iter::once(&root).chain(&injected) {
                    // ast-grep itself skips a file without the longest text of the pattern, even when that is a token
                    // that a match can lack.
                    if let Some(pattern) = patterns.get(doc.lang())
                        && content.contains(&*pattern.fixed_string())
                    {
                        for found in doc.root().find_all(pattern) {
                            emit(&found, None);
                        }
                    }
                }
            }
            QueryKind::Scan { rules, base } => {
                let absolute = Path::new(path).canonicalize().unwrap_or_default();
                let relative = absolute.strip_prefix(base).unwrap_or(Path::new(path));
                for doc in std::iter::once(&root).chain(&injected) {
                    let scan = CombinedScan::new(rules.get_rule_from_lang(relative, *doc.lang()));
                    for (rule, found) in scan.scan(doc, false).matches {
                        for found in &found {
                            emit(found, Some(rule));
                        }
                    }
                }
            }
        }
    }
}

fn file_types(files: &HashMap<SupportLang, Prefilter>) -> Result<Types> {
    let mut types = TypesBuilder::new();
    for definition in files.keys().flat_map(|lang| lang.file_types().definitions().to_vec()) {
        for glob in definition.globs() {
            types.add(definition.name(), glob)?;
        }
        types.select(definition.name());
    }
    Ok(types.build()?)
}

/// `NG_NO_PREFILTER`: parse every file of the language as ast-grep does, for a reference result.
fn no_prefilter() -> bool {
    std::env::var_os("NG_NO_PREFILTER").is_some()
}

/// The languages that ast-grep also searches inside files of `lang`, such as a script in HTML.
fn embedded_langs(lang: SupportLang) -> Vec<SupportLang> {
    lang.injectable_languages().unwrap_or_default().iter().filter_map(|name| name.parse().ok()).collect()
}

#[derive(Clone, Copy)]
struct Found {
    any: bool,
    /// A rule with the severity `error` matched.
    errors: bool,
}

/// Matches that share lines, with the lines around them.
struct Block {
    lang: SupportLang,
    text: String,
    trailing: String,
    first_line: usize,
    last_line: usize,
    /// The offset of the last match's end.
    end: usize,
}

impl Block {
    /// Adds a match to the last block, or prints that and starts the next one: what ast-grep prints into a pipe.
    fn add(
        last: &mut Option<Self>,
        found: &NodeMatch<Doc>,
        path: &str,
        content: &str,
        around: (usize, usize),
        out: &mut Vec<u8>,
    ) {
        let shown = found.display_context(around.0, around.1);
        let range = found.range();
        if let Some(block) = last.as_mut().filter(|block| block.lang == *found.lang()) {
            if range.start < block.end {
                return;
            }
            // ast-grep compares with the end of the first match in the block, also after it has grown.
            if shown.start_line <= block.last_line + around.1 {
                block.text += &content[block.end..range.start];
                block.text += &shown.matched;
                shown.trailing.clone_into(&mut block.trailing);
                block.end = range.end;
                return;
            }
            block.print(path, out);
            out.extend_from_slice(b"--\n");
        } else if let Some(block) = last {
            block.print(path, out);
        }
        *last = Some(Self {
            lang: *found.lang(),
            text: [shown.leading, &shown.matched].concat(),
            trailing: shown.trailing.to_owned(),
            first_line: shown.start_line + 1,
            last_line: found.end_pos().line() + 1,
            end: range.end,
        });
    }

    fn print(&self, path: &str, out: &mut Vec<u8>) {
        for (i, line) in [&*self.text, &self.trailing].concat().lines().enumerate() {
            let _ = writeln!(out, "{path}:{}:{line}", self.first_line + i);
        }
    }
}

/// `around`: how many lines to show before and after a match.
fn search(query: &Query, args: &CommonArgs, around: (usize, usize)) -> Result<Found> {
    let targets = targets(query, args)?;
    trace("targets");
    let errors = AtomicBool::new(false);
    let outputs = par_targets(
        args.scope.threads(),
        &targets,
        || (),
        |(), target| {
            let lang = SupportLang::from_path(&target.path)?;
            let content = std::fs::read(&target.path).ok()?;
            if !query.files[&lang].admits(&content) {
                return None;
            }
            let content =
                String::from_utf8(content).ok().filter(|content| !content.is_empty() && !too_large(content))?;
            let (mut out, mut block) = (Vec::new(), None);
            query.search(&target.path, lang, &content, |found, rule| {
                if rule.is_some_and(|rule| matches!(rule.severity, Severity::Error)) {
                    errors.store(true, Ordering::Relaxed);
                }
                if args.json.is_some() {
                    let _ = writeln!(out, "{}", match_json(&target.path, found, rule, around));
                } else if around != (0, 0) {
                    Block::add(&mut block, found, &target.path, &content, around, &mut out);
                } else {
                    let start = found.start_pos();
                    let (line, column) = (start.line() + 1, start.column(found) + 1);
                    let _ = writeln!(out, "{}:{line}:{column}: {}", target.path, found.text());
                }
            });
            if let Some(block) = block {
                block.print(&target.path, &mut out);
            }
            out.shrink_to_fit();
            (!out.is_empty()).then_some(out)
        },
    );
    trace("search");
    let mut stdout = std::io::stdout().lock();
    for output in &outputs {
        if stdout.write_all(output).is_err() {
            break; // stdout is closed
        }
    }
    trace("print");
    Ok(Found { any: !outputs.is_empty(), errors: errors.into_inner() })
}

/// The files to read: what the index selects, or every file of a searched language.
fn targets(query: &Query, args: &CommonArgs) -> Result<Vec<Target>> {
    let wanted = |path: &Path| SupportLang::from_path(path).is_some_and(|lang| query.files.contains_key(&lang));
    let condition = Prefilter::or(query.files.values().cloned().collect()).folded;
    if !no_prefilter()
        && let Some(mut targets) = args.scope.indexed_past_nul(&args.paths, &condition, &query.types)?
    {
        targets.retain(|target| wanted(Path::new(&target.path)));
        // ast-grep shows no `./`, also when it is in the argument.
        for target in &mut targets {
            if let Some(path) = target.path.strip_prefix("./") {
                target.path = path.to_owned();
            }
        }
        return Ok(targets);
    }
    let found = Mutex::new(Vec::new());
    args.scope.walker_of(&args.paths, &query.types)?.build_parallel().run(|| {
        Box::new(|entry| {
            match entry {
                Ok(entry) if entry.file_type().is_some_and(|t| t.is_file()) && wanted(entry.path()) => {
                    let path = entry.path().strip_prefix("./").unwrap_or(entry.path());
                    // shortcut: a path that is not UTF-8 is skipped, as in the index; make `Target::path` a `PathBuf`
                    // when a user reports one.
                    if let Some(path) = path.to_str() {
                        let size = entry.metadata().map_or(0, |m| m.len());
                        let target = Target { path: path.to_owned(), size, text: None };
                        found.lock().unwrap_or_else(std::sync::PoisonError::into_inner).push(target);
                    }
                }
                Ok(_) => {}
                Err(err) => eprintln!("ng: {err}"),
            }
            WalkState::Continue
        })
    });
    let mut targets = found.into_inner().unwrap_or_else(std::sync::PoisonError::into_inner);
    targets.sort_unstable_by(|a, b| a.path.cmp(&b.path));
    Ok(targets)
}

/// ast-grep's own limit: a file over both numbers is skipped.
fn too_large(content: &str) -> bool {
    content.len() > 3_000_000 && content.lines().count() > 200_000
}

/// One match in the format of `ast-grep --json=stream`.
fn match_json(
    path: &str,
    found: &NodeMatch<Doc>,
    rule: Option<&RuleConfig<SupportLang>>,
    context: (usize, usize),
) -> Value {
    let shown = found.display_context(context.0, context.1);
    let mut out = node_json(found);
    out["file"] = path.into();
    out["lines"] = format!("{}{}{}", shown.leading, shown.matched, shown.trailing).into();
    out["charCount"] = json!({ "leading": shown.leading.chars().count(), "trailing": shown.trailing.chars().count() });
    // The suggestion of the rule's `fix`: printing it changes no file.
    if let Some((rule, fixer)) = rule.and_then(|rule| Some((rule, rule.fixer.first()?))) {
        let edit = found.make_edit(&rule.matcher, fixer);
        out["replacement"] = String::from_utf8_lossy(&edit.inserted_text).into();
        out["replacementOffsets"] = json!({ "start": edit.position, "end": edit.position + edit.deleted_length });
    }
    out["language"] = found.lang().to_string().into();
    let env = found.get_env();
    let (mut single, mut multi, mut transformed) = (json!({}), json!({}), json!({}));
    let mut any = false;
    for var in env.get_matched_variables() {
        any = true;
        match var {
            MetaVariable::Capture(name, _) => {
                if let Some(node) = env.get_match(&name) {
                    single[name] = node_json(node);
                } else if let Some(text) = env.get_transformed(&name) {
                    transformed[name] = String::from_utf8_lossy(text).into();
                }
            }
            MetaVariable::MultiCapture(name) => {
                multi[&name] = env.get_multiple_matches(&name).iter().map(node_json).collect();
            }
            _ => {}
        }
    }
    if any {
        // ast-grep has them in the order of a hash map, another one in every run.
        for names in [&mut single, &mut multi, &mut transformed] {
            names.as_object_mut().expect("made as an object").sort_keys();
        }
        out["metaVariables"] = json!({ "single": single, "multi": multi, "transformed": transformed });
    }
    if let Some(rule) = rule {
        out["ruleId"] = rule.id.clone().into();
        out["severity"] = json!(rule.severity);
        out["note"] = json!(rule.note);
        out["message"] = rule.get_message(found).into();
        let label = |label: &ast_grep_config::Label<Doc>| {
            let mut out = span_json(&label.start_node, &label.end_node);
            if let Some(message) = label.message {
                out["message"] = message.into();
            }
            out["style"] = json!(label.style);
            out
        };
        let mut labels = rule.get_labels(found);
        // Those of the rule's `labels` come from a hash map, in another order in every run of ast-grep. Without them
        // the order is that of the match: the node itself, then what `inside` and `has` found.
        if rule.labels.is_some() {
            labels.sort_by_key(|label| label.start_node.range().start);
        }
        out["labels"] = labels.iter().map(label).collect();
    }
    out
}

fn node_json(node: &Node<Doc>) -> Value {
    span_json(node, node)
}

/// From the start of one node to the end of another of the same file.
fn span_json(first: &Node<Doc>, last: &Node<Doc>) -> Value {
    let (start, end) = (first.start_pos(), last.end_pos());
    let bytes = first.range().start..last.range().end;
    json!({
        "text": first.root().get_text()[bytes.clone()],
        "range": {
            "byteOffset": { "start": bytes.start, "end": bytes.end },
            "start": { "line": start.line(), "column": start.column(first) },
            "end": { "line": end.line(), "column": end.column(last) },
        },
    })
}
