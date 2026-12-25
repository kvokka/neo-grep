use tree_sitter::Node;

/// The kind that a chunk shows for what it defines.
fn kind(node: Node, in_function: bool, source: &str) -> Option<&'static str> {
    Some(match node.kind() {
        "function_declaration"
        | "generator_function_declaration"
        | "function_definition"
        | "function_item"
        | "method_definition"
        | "method_declaration"
        | "constructor_declaration"
        | "init_declaration"
        | "method"
        | "singleton_method"
        | "function_signature"
        | "abstract_method_signature"
        | "macro_definition"
        | "preproc_function_def"
        | "test_declaration"
        | "function"
        | "create_function" => "function",
        // In C, `struct x *f;` uses the specifier as a plain type.
        "class_specifier" | "struct_specifier" | "union_specifier" | "enum_specifier"
            if node.child_by_field_name("body").is_none() =>
        {
            return None;
        }
        "class_declaration"
        | "abstract_class_declaration"
        | "class_definition"
        | "class_specifier"
        | "class"
        | "object_definition"
        | "object_declaration"
        | "companion_object"
        | "impl_item"
        | "instance"
        | "record_declaration" => "class",
        "interface_declaration" | "protocol_declaration" | "interface_type_definition" => "interface",
        "struct_item" | "struct_specifier" | "struct_declaration" | "union_item" | "union_specifier" | "data_type"
        | "newtype" => "struct",
        "enum_item" | "enum_declaration" | "enum_specifier" | "enum_definition" | "enum_type_definition" => "enum",
        "trait_item" | "trait_definition" | "trait_declaration" => "trait",
        "type_alias_declaration"
        | "type_item"
        | "type_declaration"
        | "type_definition"
        | "type_alias"
        | "typealias_declaration"
        | "type_synomym"
        | "type_synonym"
        | "object_type_definition"
        | "input_object_type_definition"
        | "union_type_definition"
        | "scalar_type_definition"
        | "create_table"
        | "create_view"
        | "create_index"
        | "create_trigger"
        | "operation_definition"
        | "fragment_definition" => "type",
        "mod_item" | "internal_module" | "module" | "namespace_definition" | "namespace_declaration" => "module",
        "lexical_declaration"
        | "variable_declaration"
        | "const_item"
        | "static_item"
        | "const_declaration"
        | "var_declaration"
        | "property_declaration"
        | "public_field_definition"
        | "val_definition" => {
            if in_function && node.end_position().row - node.start_position().row < 2 {
                return None;
            }
            let text = &source.as_bytes()[node.byte_range()];
            let head = &text[..text.len().min(400)];
            let has = |word: &[u8]| head.windows(word.len()).any(|window| window == word);
            if has(b"=>") || has(b"function") { "function" } else { "const" }
        }
        "call" => match &source[node.child(0)?.byte_range()] {
            "def" | "defp" | "defmacro" => "function",
            "defmodule" => "module",
            "defprotocol" => "interface",
            "defimpl" => "class",
            _ => return None,
        },
        _ => return None,
    })
}

/// Kind and name if the node defines something that is worth its own chunk.
pub(super) fn definition(node: Node, in_function: bool, source: &str) -> Option<(&'static str, String)> {
    if !node.is_named() {
        return None;
    }
    if matches!(
        node.kind(),
        "export_statement" | "decorated_definition" | "template_declaration" | "ambient_declaration" | "statement"
    ) {
        let inner = node.child_by_field_name("declaration").or_else(|| node.child_by_field_name("definition"));
        return match inner {
            Some(inner) => definition(inner, in_function, source),
            None => node.named_children(&mut node.walk()).find_map(|child| definition(child, in_function, source)),
        };
    }
    let kind = kind(node, in_function, source)?;
    let name = if node.kind() == "call" {
        let arguments = node.named_child(1).map_or("", |arguments| &source[arguments.byte_range()]);
        let end = arguments.find(|c: char| !(c.is_alphanumeric() || "_.!?".contains(c))).unwrap_or(arguments.len());
        arguments[..end].to_owned()
    } else {
        name(node, source)
    };
    Some((kind, name))
}

fn name(mut node: Node, source: &str) -> String {
    let text = |node: Node| source[node.byte_range()].chars().take(80).collect();
    for _ in 0..6 {
        if let Some(name) = node.child_by_field_name("name") {
            return text(name);
        }
        let inner = ["declarator", "declaration", "definition"].iter().find_map(|name| node.child_by_field_name(name));
        if inner.is_none() && node.kind().contains("identifier") {
            return text(node);
        }
        let leads_to_name =
            |child: &Node| ["identifier", "declarator", "_spec", "name"].iter().any(|end| child.kind().ends_with(end));
        let Some(next) = inner.or_else(|| node.named_children(&mut node.walk()).find(leads_to_name)) else { break };
        node = next;
    }
    String::new()
}
