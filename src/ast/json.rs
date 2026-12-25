use ast_grep_config::RuleConfig;
use ast_grep_core::meta_var::MetaVariable;
use ast_grep_core::{Node, NodeMatch};
use ast_grep_language::SupportLang;
use serde_json::{Value, json};

use super::Doc;

/// One match in the format of `ast-grep --json=stream`.
pub(super) fn match_json(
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
