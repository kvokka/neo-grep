//! What language a file is in, by its extension.

use std::path::Path;

use ast_grep_language::{LanguageExt, SupportLang};
use tree_sitter::Language;

/// semble's names for extensions that are not the name itself.
const NAMES: &str = "abl:cls,p,w actionscript:as ada:adb,ads apex:trigger arduino:ino asciidoc:adoc asm:s bash:sh \
    batch:bat,cmd bibtex:bib bitbake:bb,bbappend,bbclass brightscript:brs c:h c3:c3i,c3t caddy:caddyfile cfml:cfc \
    chuck:ck clarity:clar clojure:clj,cljc,cljs cobol:cbl,cob commonlisp:cl,lisp cooklang:cook cpp:cc,cxx,hpp,hxx \
    crystal:cr csharp:cs cuda:cu devicetree:dts,dtsi diff:patch djot:dj dot:gv eex:leex elisp:el elixir:ex,exs \
    elsa:lc elvish:elv embeddedtemplate:erb erlang:erl,hrl facility:fsd faust:dsp fennel:fnl firrtl:fir forth:4th,fth \
    fortran:f,f03,f08,f90,f95 fsharp:fs,fsx fsharp_signature:fsi func:fc gap:g,gi gdscript:gd glimmer:hbs gn:gni \
    gnuplot:gp,plt godot_resource:tres,tscn gomod:mod graphql:gql groovy:gradle haskell:hs haxe:hx html:htm idris:idr \
    ini:cfg javascript:cjs,js,jsx,mjs jinja2:j2 jsonnet:libsonnet julia:jl kcl:k kotlin:kt,kts latex:tex \
    ledger:journal,ldg linkerscript:lds llvm:ll make:makefile,mk markdown:md mermaid:mmd netlinx:axi,axs nginx:conf \
    nickel:ncl nim:nims nushell:nu objc:m ocaml:ml ocaml_interface:mli ocamllex:mll openscad:scad pascal:pas perl:pl,pm \
    po:pot poe_filter:filter postscript:eps,ps powershell:ps1,psd1,psm1 prolog:pro puppet:pp purescript:purs \
    python:py,pyi,pyw qmljs:qml racket:rkt razor:cshtml re2c:re rescript:res,resi ruby:rb rust:rs scheme:scm \
    smalltalk:st sml:fun,sig snakemake:smk solidity:sol souffle:dl sourcepawn:inc,sp sql_bigquery:bq squirrel:nut \
    starlark:bzl,star superhtml:shtml sway:sw systemverilog:sv,svh tablegen:td teal:tl terraform:tf,tfvars \
    textproto:pbtxt tlaplus:tla turtle:ttl typescript:cts,mts,ts typespec:tsp typoscript:tsconfig uxntal:tal vhdl:vhd \
    vhs:tape wolfram:wl xml:xsl,xslt yaml:yml";

/// In lower case, empty when there is none.
pub fn extension(path: &str) -> String {
    Path::new(path).extension().and_then(|extension| extension.to_str()).unwrap_or_default().to_lowercase()
}

/// The name of the language of files with this extension.
pub fn name(extension: &str) -> &str {
    let named = NAMES.split(' ').filter_map(|entry| entry.split_once(':'));
    let name = named.into_iter().find(|(_, extensions)| extensions.split(',').any(|known| known == extension));
    name.map_or(extension, |(name, _)| name)
}

/// Whether the file at `path` is documentation. No `.txt`: most of these are for tools, as `CMakeLists.txt`.
pub fn is_document(path: &str) -> bool {
    matches!(name(&extension(path)), "markdown" | "mdx" | "rst" | "asciidoc")
}

/// The grammars that `ng ast` brings: two versions of a grammar export the same C symbol, and the linker keeps one.
// shortcut: no grammar for TOML, SQL, Vue, CMake and other languages that semble parses, add one when a user needs it.
pub fn grammar(extension: &str) -> Option<Language> {
    let language = match extension {
        "bash" | "sh" | "zsh" => SupportLang::Bash,
        "c" => SupportLang::C,
        // Most C reads the same in both, and C++ in a `.h` file only in this one.
        "cc" | "cpp" | "cu" | "cuh" | "cxx" | "h" | "hh" | "hpp" | "hxx" | "inl" | "ipp" | "tpp" => SupportLang::Cpp,
        "cjs" | "js" | "jsx" | "mjs" => SupportLang::JavaScript,
        "cs" => SupportLang::CSharp,
        "css" => SupportLang::Css,
        "cts" | "mts" | "ts" => SupportLang::TypeScript,
        "dart" => SupportLang::Dart,
        "ex" | "exs" => SupportLang::Elixir,
        "go" => SupportLang::Go,
        "hcl" | "tf" | "tfvars" => SupportLang::Hcl,
        "hs" => SupportLang::Haskell,
        "htm" | "html" => SupportLang::Html,
        "java" => SupportLang::Java,
        "kt" | "kts" => SupportLang::Kotlin,
        "lua" => SupportLang::Lua,
        "markdown" | "md" => SupportLang::Markdown,
        "nix" => SupportLang::Nix,
        "php" => SupportLang::Php,
        // Starlark is a subset of Python.
        "bzl" | "py" | "pyi" | "pyw" | "star" => SupportLang::Python,
        "rb" => SupportLang::Ruby,
        "rs" => SupportLang::Rust,
        "scala" => SupportLang::Scala,
        "sol" => SupportLang::Solidity,
        "swift" => SupportLang::Swift,
        "tsx" => SupportLang::Tsx,
        "yaml" | "yml" => SupportLang::Yaml,
        "zig" => SupportLang::Zig,
        // JSON has a grammar too, but nothing in it is a definition.
        _ => return None,
    };
    Some(language.get_ts_language())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn extensions_have_names() {
        let name_of = |path| name(&extension(path)).to_owned();
        assert_eq!(
            ["a.rs", "x/b.PY", "c.go", "d.txt", "Makefile", ".env"].map(name_of),
            ["rust", "python", "go", "txt", "", ""]
        );
    }
}
