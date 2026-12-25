"""Evidence-bounded programming-language knowledge for MINTRA.

This circuit stores conceptual reference material and language profiles. It does
not parse, compile, execute, install, fetch packages, or persist source code.
All source references remain SOURCE_UNVERIFIED until independently authenticated.
"""
from __future__ import annotations

import re
from typing import Iterable

from src.mintra_agent import EvidenceItem, MINTRAAgent, MintraRequest


PROGRAMMING_LANGUAGE_SCHEMA = "nebula.mintra_programming_language_knowledge/1"
PROGRAMMING_LANGUAGE_STATUS = "SOURCE_UNVERIFIED"

PROGRAMMING_LANGUAGE_SOURCES = (
    {
        "source_id": "PYTHON_OFFICIAL_DOCUMENTATION",
        "title": "Python Documentation — Tutorial and Language Reference",
        "publisher": "Python Software Foundation",
        "url": "https://docs.python.org/3/",
        "scope": ["syntax", "data_model", "execution_model", "modules", "standard_library"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
    {
        "source_id": "MDN_JAVASCRIPT_GUIDE",
        "title": "JavaScript Guide and Reference",
        "publisher": "MDN Web Docs",
        "url": "https://developer.mozilla.org/en-US/docs/Web/JavaScript/Guide",
        "scope": ["grammar", "types", "control_flow", "functions", "objects", "modules", "runtime"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
    {
        "source_id": "TYPESCRIPT_HANDBOOK",
        "title": "The TypeScript Handbook",
        "publisher": "Microsoft TypeScript",
        "url": "https://www.typescriptlang.org/docs/handbook/intro.html",
        "scope": ["static_type_checking", "type_system", "javascript_interoperability", "compiler_options"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
    {
        "source_id": "JAVA_LANGUAGE_SPECIFICATION",
        "title": "The Java Language Specification",
        "publisher": "Oracle",
        "url": "https://docs.oracle.com/javase/specs/jls/se26/html/",
        "scope": ["grammar", "types", "expressions", "statements", "classes", "exceptions"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
    {
        "source_id": "GO_OFFICIAL_DOCUMENTATION",
        "title": "The Go Programming Language Documentation",
        "publisher": "The Go Authors",
        "url": "https://go.dev/doc/",
        "scope": ["language_specification", "packages", "modules", "concurrency", "testing", "toolchain"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
    {
        "source_id": "RUST_BOOK",
        "title": "The Rust Programming Language",
        "publisher": "The Rust Project",
        "url": "https://doc.rust-lang.org/book/",
        "scope": ["ownership", "borrowing", "types", "error_handling", "modules", "concurrency"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
    {
        "source_id": "POSTGRESQL_SQL_DOCUMENTATION",
        "title": "PostgreSQL Documentation — The SQL Language",
        "publisher": "The PostgreSQL Global Development Group",
        "url": "https://www.postgresql.org/docs/current/sql.html",
        "scope": ["sql_syntax", "data_types", "tables", "queries", "functions", "dialect_specifics"],
        "source_status": PROGRAMMING_LANGUAGE_STATUS,
    },
)

PROGRAMMING_LANGUAGES = (
    {
        "language_id": "PYTHON",
        "name": "Python",
        "category": "GENERAL_PURPOSE_PROGRAMMING_LANGUAGE",
        "typing_model": "DYNAMIC_TYPING_WITH_OPTIONAL_TYPE_ANNOTATIONS",
        "execution_model": "IMPLEMENTATION_AND_RUNTIME_DEPENDENT",
        "paradigms": ["procedural", "object_oriented", "functional"],
        "source_ids": ["PYTHON_OFFICIAL_DOCUMENTATION"],
        "caveats": ["Do not treat CPython implementation details as universal guarantees for every Python implementation.", "Type annotations do not by themselves enforce runtime types."],
    },
    {
        "language_id": "JAVASCRIPT",
        "name": "JavaScript",
        "category": "GENERAL_PURPOSE_PROGRAMMING_LANGUAGE",
        "typing_model": "DYNAMIC_TYPING",
        "execution_model": "ECMASCRIPT_ENGINE_WITH_HOST_RUNTIME_APIS",
        "paradigms": ["imperative", "object_oriented", "functional"],
        "source_ids": ["MDN_JAVASCRIPT_GUIDE"],
        "caveats": ["Separate ECMAScript language features from browser, Node.js, and other host APIs.", "JavaScript is not the Java language."],
    },
    {
        "language_id": "TYPESCRIPT",
        "name": "TypeScript",
        "category": "JAVASCRIPT_TYPED_LANGUAGE",
        "typing_model": "STATIC_TYPE_CHECKING_WITH_TYPE_ERASURE",
        "execution_model": "TRANSPILED_OR_EMITTED_JAVASCRIPT_RUN_BY_A_JAVASCRIPT_RUNTIME",
        "paradigms": ["imperative", "object_oriented", "functional"],
        "source_ids": ["TYPESCRIPT_HANDBOOK", "MDN_JAVASCRIPT_GUIDE"],
        "caveats": ["Static type checking does not replace runtime validation of untrusted data.", "TypeScript output and runtime behavior depend on compiler options and the JavaScript host."],
    },
    {
        "language_id": "JAVA",
        "name": "Java",
        "category": "GENERAL_PURPOSE_PROGRAMMING_LANGUAGE",
        "typing_model": "STATIC_STRONG_TYPING",
        "execution_model": "COMPILATION_TO_CLASS_FILES_AND_JVM_EXECUTION",
        "paradigms": ["object_oriented", "imperative", "functional_features"],
        "source_ids": ["JAVA_LANGUAGE_SPECIFICATION"],
        "caveats": ["Language specification, JVM specification, and standard library documentation describe different layers.", "Preview features and release-specific behavior must be version-labelled."],
    },
    {
        "language_id": "GO",
        "name": "Go",
        "category": "GENERAL_PURPOSE_PROGRAMMING_LANGUAGE",
        "typing_model": "STATIC_TYPING",
        "execution_model": "COMPILED_TOOLCHAIN_WITH_GARBAGE_COLLECTED_RUNTIME",
        "paradigms": ["procedural", "concurrent", "interface_oriented"],
        "source_ids": ["GO_OFFICIAL_DOCUMENTATION"],
        "caveats": ["Concurrency correctness still requires synchronization and memory-model reasoning.", "Compiler and standard-library behavior must be checked against the selected Go release."],
    },
    {
        "language_id": "RUST",
        "name": "Rust",
        "category": "GENERAL_PURPOSE_SYSTEMS_PROGRAMMING_LANGUAGE",
        "typing_model": "STATIC_TYPING_WITH_OWNERSHIP_AND_BORROW_CHECKING",
        "execution_model": "COMPILED_NATIVE_OR_TARGET_SPECIFIC_ARTIFACTS",
        "paradigms": ["imperative", "functional", "systems_programming"],
        "source_ids": ["RUST_BOOK"],
        "caveats": ["Ownership and borrowing rules do not prove all application-level correctness or security properties.", "Edition, compiler version, target, and dependency versions affect compatibility."],
    },
    {
        "language_id": "SQL",
        "name": "SQL",
        "category": "DECLARATIVE_QUERY_LANGUAGE",
        "typing_model": "SCHEMA_AND_DIALECT_DEPENDENT_TYPES",
        "execution_model": "DATABASE_ENGINE_QUERY_PLANNING_AND_EXECUTION",
        "paradigms": ["declarative", "set_oriented"],
        "source_ids": ["POSTGRESQL_SQL_DOCUMENTATION"],
        "caveats": ["SQL dialects and vendor extensions differ; PostgreSQL documentation is not a universal SQL specification.", "Query plans and transaction behavior depend on the database engine and configuration."],
    },
)

PROGRAMMING_LANGUAGE_TOPICS = (
    {
        "topic_id": "CODE_01",
        "title": "Programming language foundations and syntax",
        "summary": "A programming language defines rules for expressing computations. Syntax describes well-formed program forms; semantics describes what those forms mean. Lexers, parsers, grammars, language specifications, and versioned documentation describe different parts of this contract.",
        "key_terms": ["syntax", "semantics", "grammar", "lexer", "parser", "language specification", "ไวยากรณ์", "ความหมายภาษา"],
        "source_ids": ["PYTHON_OFFICIAL_DOCUMENTATION", "MDN_JAVASCRIPT_GUIDE", "JAVA_LANGUAGE_SPECIFICATION"],
        "caveats": ["A code snippet can be syntactically valid but semantically incorrect.", "Syntax and semantics vary by language version."],
    },
    {
        "topic_id": "CODE_02",
        "title": "Types, values, and data representation",
        "summary": "Types classify values and constrain permitted operations. Languages differ in static versus dynamic checking, inference, mutability, nullability, generics, structural or nominal compatibility, and runtime representation.",
        "key_terms": ["type", "value", "static typing", "dynamic typing", "type inference", "generic", "nullability", "ชนิดข้อมูล", "ตัวแปร"],
        "source_ids": ["TYPESCRIPT_HANDBOOK", "JAVA_LANGUAGE_SPECIFICATION", "RUST_BOOK", "MDN_JAVASCRIPT_GUIDE"],
        "caveats": ["Static checking cannot establish every runtime property.", "The same type-system term may have different precise meanings across languages."],
    },
    {
        "topic_id": "CODE_03",
        "title": "Expressions, operators, and control flow",
        "summary": "Expressions compute values; statements and control structures determine evaluation order and branching. Common constructs include conditionals, loops, pattern matching, short-circuit operators, and early returns.",
        "key_terms": ["expression", "operator", "if", "loop", "iteration", "pattern matching", "branch", "control flow", "เงื่อนไข", "วนลูป"],
        "source_ids": ["PYTHON_OFFICIAL_DOCUMENTATION", "MDN_JAVASCRIPT_GUIDE", "JAVA_LANGUAGE_SPECIFICATION", "GO_OFFICIAL_DOCUMENTATION"],
        "caveats": ["Operator precedence, evaluation order, and truthiness rules are language-specific."],
    },
    {
        "topic_id": "CODE_04",
        "title": "Functions, scope, and abstraction",
        "summary": "Functions package reusable behavior and define parameter, return, scope, and lifetime rules. Abstraction mechanisms include closures, methods, interfaces, generics, modules, and higher-order functions.",
        "key_terms": ["function", "method", "parameter", "return", "scope", "closure", "recursion", "interface", "abstraction", "ฟังก์ชัน"],
        "source_ids": ["PYTHON_OFFICIAL_DOCUMENTATION", "MDN_JAVASCRIPT_GUIDE", "GO_OFFICIAL_DOCUMENTATION", "RUST_BOOK"],
        "caveats": ["Closures, overloading, dispatch, and parameter passing differ between languages."],
    },
    {
        "topic_id": "CODE_05",
        "title": "Programming paradigms and software structure",
        "summary": "Procedural, object-oriented, functional, declarative, and concurrent styles are approaches that languages may support in different combinations. Classes, prototypes, interfaces, traits, modules, and packages provide distinct composition mechanisms.",
        "key_terms": ["procedural", "object oriented", "functional", "declarative", "class", "object", "prototype", "trait", "module", "paradigm", "เชิงวัตถุ"],
        "source_ids": ["MDN_JAVASCRIPT_GUIDE", "JAVA_LANGUAGE_SPECIFICATION", "RUST_BOOK", "GO_OFFICIAL_DOCUMENTATION"],
        "caveats": ["A language supporting a paradigm does not require every program to use it.", "Similar names such as class, interface, and trait are not interchangeable specifications."],
    },
    {
        "topic_id": "CODE_06",
        "title": "Memory, ownership, and resource lifetime",
        "summary": "Languages and runtimes manage memory and resource lifetimes using different combinations of garbage collection, ownership, borrowing, reference counting, explicit allocation, and deterministic cleanup.",
        "key_terms": ["memory", "heap", "stack", "garbage collection", "ownership", "borrowing", "lifetime", "resource management", "หน่วยความจำ"],
        "source_ids": ["RUST_BOOK", "GO_OFFICIAL_DOCUMENTATION", "PYTHON_OFFICIAL_DOCUMENTATION"],
        "caveats": ["Stack and heap are implementation concepts, not a complete description of every language's memory model.", "Memory safety does not automatically guarantee freedom from logic errors or resource exhaustion."],
    },
    {
        "topic_id": "CODE_07",
        "title": "Errors, exceptions, and failure handling",
        "summary": "Languages expose different failure models, including exceptions, explicit result values, error returns, panics, and checked or unchecked conditions. Reliable code makes failure paths visible and avoids silently converting unknown failures into success.",
        "key_terms": ["error", "exception", "result", "panic", "try", "catch", "finally", "error handling", "ข้อผิดพลาด"],
        "source_ids": ["PYTHON_OFFICIAL_DOCUMENTATION", "JAVA_LANGUAGE_SPECIFICATION", "RUST_BOOK", "GO_OFFICIAL_DOCUMENTATION"],
        "caveats": ["Do not assume one language's exception or result conventions apply to another.", "Catching an error does not prove the underlying state is safe to continue using."],
    },
    {
        "topic_id": "CODE_08",
        "title": "Modules, packages, dependencies, and build systems",
        "summary": "Modules and packages organize reusable code. Build tools and package managers resolve dependencies, compile or bundle artifacts, and define reproducible environments; lockfiles, version constraints, checksums, and provenance affect supply-chain integrity.",
        "key_terms": ["module", "package", "dependency", "package manager", "lockfile", "build", "compiler", "linker", "dependency management", "แพ็กเกจ"],
        "source_ids": ["PYTHON_OFFICIAL_DOCUMENTATION", "GO_OFFICIAL_DOCUMENTATION", "RUST_BOOK", "MDN_JAVASCRIPT_GUIDE"],
        "caveats": ["Package names and versions are not proof of trustworthiness.", "Never install or execute a dependency merely because a code sample references it."],
    },
    {
        "topic_id": "CODE_09",
        "title": "Compiler, interpreter, runtime, and host environment",
        "summary": "A language specification, compiler or interpreter, runtime engine, standard library, and host APIs are separate layers. A program's behavior can depend on the implementation, target platform, runtime version, configuration, and external environment.",
        "key_terms": ["compiler", "interpreter", "runtime", "virtual machine", "bytecode", "transpiler", "host api", "execution model", "คอมไพเลอร์", "รันไทม์"],
        "source_ids": ["MDN_JAVASCRIPT_GUIDE", "JAVA_LANGUAGE_SPECIFICATION", "GO_OFFICIAL_DOCUMENTATION", "PYTHON_OFFICIAL_DOCUMENTATION"],
        "caveats": ["The compiled-versus-interpreted distinction is often an oversimplification.", "Do not infer runtime capabilities from language syntax alone."],
    },
    {
        "topic_id": "CODE_10",
        "title": "Testing, debugging, and static analysis",
        "summary": "Testing checks selected behavior under specified conditions. Unit, integration, property-based, fuzz, and end-to-end tests provide different coverage; linters, type checkers, formatters, debuggers, and static analyzers provide different forms of evidence.",
        "key_terms": ["test", "unit test", "integration test", "fuzzing", "debugging", "lint", "static analysis", "type checker", "coverage", "ทดสอบ"],
        "source_ids": ["GO_OFFICIAL_DOCUMENTATION", "TYPESCRIPT_HANDBOOK", "RUST_BOOK"],
        "caveats": ["Authored tests are not executed tests.", "Passing tests do not prove correctness outside the tested cases or environment."],
    },
    {
        "topic_id": "CODE_11",
        "title": "Secure coding and untrusted input",
        "summary": "Secure programming validates untrusted inputs, enforces authorization at boundaries, uses parameterized database operations, protects secrets, constrains resource use, and treats dependencies and generated code as supply-chain inputs.",
        "key_terms": ["security", "validation", "authorization", "injection", "secret", "sandbox", "untrusted input", "supply chain", "ความปลอดภัย"],
        "source_ids": ["POSTGRESQL_SQL_DOCUMENTATION", "MDN_JAVASCRIPT_GUIDE", "PYTHON_OFFICIAL_DOCUMENTATION"],
        "caveats": ["This topic is a conceptual checklist, not a security audit or proof of safety.", "Language-level safeguards do not replace application threat modelling and deployment controls."],
    },
    {
        "topic_id": "CODE_12",
        "title": "SQL and declarative data operations",
        "summary": "SQL expresses data definition, queries, and data manipulation declaratively. Database engines interpret SQL using dialect-specific syntax, data types, constraints, transactions, and query planners.",
        "key_terms": ["SQL", "query", "select", "join", "transaction", "schema", "database", "dialect", "ฐานข้อมูล"],
        "source_ids": ["POSTGRESQL_SQL_DOCUMENTATION"],
        "caveats": ["The included reference is PostgreSQL documentation; other database engines may differ.", "A query's effects depend on privileges, transaction state, schema, and database configuration."],
    },
)


class MintraProgrammingLanguageKnowledge:
    """Queryable programming-language reference routed to one existing MINTRAAgent."""

    def __init__(self, agent: MINTRAAgent):
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        self.agent = agent
        self._topics = {item["topic_id"]: item for item in PROGRAMMING_LANGUAGE_TOPICS}
        self._languages = {item["language_id"]: item for item in PROGRAMMING_LANGUAGES}
        self._sources = {item["source_id"]: item for item in PROGRAMMING_LANGUAGE_SOURCES}

    def inspect(self) -> dict:
        return {
            "schema": PROGRAMMING_LANGUAGE_SCHEMA,
            "agent_identity": "MINTRA",
            "topic_count": len(self._topics),
            "language_count": len(self._languages),
            "source_count": len(self._sources),
            "knowledge_status": PROGRAMMING_LANGUAGE_STATUS,
            "code_execution_enabled": False,
            "compiler_or_interpreter_connected": False,
            "package_registry_connected": False,
            "repository_write_enabled": False,
            "persisted_by_circuit": False,
        }

    def list_languages(self) -> tuple[dict, ...]:
        return tuple({
            **dict(item),
            "sources": [dict(self._sources[source_id]) for source_id in item["source_ids"]],
            "knowledge_status": PROGRAMMING_LANGUAGE_STATUS,
        } for item in PROGRAMMING_LANGUAGES)

    def get_language(self, language_id: str) -> dict:
        if not isinstance(language_id, str) or not language_id.strip():
            raise ValueError("language_id must be non-empty text")
        key = language_id.strip().upper()
        if key not in self._languages:
            raise KeyError("unknown language_id")
        item = self._languages[key]
        return {
            **dict(item),
            "sources": [dict(self._sources[source_id]) for source_id in item["source_ids"]],
            "knowledge_status": PROGRAMMING_LANGUAGE_STATUS,
        }

    def list_topics(self) -> tuple[dict, ...]:
        return tuple(self.get_topic(item["topic_id"]) for item in PROGRAMMING_LANGUAGE_TOPICS)

    def get_topic(self, topic_id: str) -> dict:
        if not isinstance(topic_id, str) or topic_id not in self._topics:
            raise KeyError("unknown programming-language topic_id")
        item = self._topics[topic_id]
        return {
            "schema": "nebula.mintra_programming_language_topic/1",
            **dict(item),
            "sources": [dict(self._sources[source_id]) for source_id in item["source_ids"]],
            "knowledge_status": PROGRAMMING_LANGUAGE_STATUS,
        }

    def search_topics(self, query: str) -> tuple[dict, ...]:
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise ValueError("query must be non-empty text up to 500 characters")
        terms = re.findall(r"[a-z0-9_]+|[\u0E00-\u0E7F]+", query.lower())
        ranked = []
        for item in PROGRAMMING_LANGUAGE_TOPICS:
            haystack = " ".join((
                item["topic_id"], item["title"], item["summary"],
                " ".join(item["key_terms"]), " ".join(item["caveats"]),
            )).lower()
            score = sum(1 for term in set(terms) if term in haystack)
            if score:
                ranked.append((score, item["topic_id"], self.get_topic(item["topic_id"])))
        ranked.sort(key=lambda entry: (-entry[0], entry[1]))
        return tuple(entry[2] for entry in ranked)

    def prepare_agent_request(
        self, question: str, *, topic_ids: Iterable[str] | None = None
    ) -> MintraRequest:
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("question must be non-empty text up to 8000 characters")
        if topic_ids is None:
            selected = PROGRAMMING_LANGUAGE_TOPICS
        else:
            requested = tuple(topic_ids)
            if not requested or any(not isinstance(item, str) for item in requested):
                raise ValueError("topic_ids must contain known topic identifiers")
            unknown = set(requested) - set(self._topics)
            if unknown:
                raise ValueError("unknown programming-language topic_ids")
            selected_ids = set(requested)
            selected = tuple(
                item for item in PROGRAMMING_LANGUAGE_TOPICS
                if item["topic_id"] in selected_ids
            )
        source_ids = sorted({
            source_id for item in selected for source_id in item["source_ids"]
        })
        evidence = tuple(
            EvidenceItem(
                evidence_id="PROGRAMMING_LANGUAGE:" + source_id,
                status=PROGRAMMING_LANGUAGE_STATUS,
                summary=(
                    self._sources[source_id]["title"] + " — "
                    + "; ".join(self._sources[source_id]["scope"])
                ),
                source_uri=self._sources[source_id]["url"],
            )
            for source_id in source_ids
        )
        context = "\n".join(
            f"- {item['topic_id']} {item['title']}: {item['summary']} "
            f"Caveats: {' '.join(item['caveats'])}"
            for item in selected
        )
        message = (
            "Answer using only the supplied programming-language context and clearly "
            "distinguish language specification, implementation, runtime, and host APIs. "
            "State language/version assumptions when known. Do not claim code was parsed, "
            "compiled, executed, tested, installed, or security-audited. Treat all source "
            "references as SOURCE_UNVERIFIED and never invent citations or tool results. "
            "No external action is authorized.\n\n"
            f"Question: {question.strip()}\n\nProgramming-language context:\n{context}"
        )
        return MintraRequest(message=message, evidence=evidence)

    def ask(self, question: str, *, topic_ids: Iterable[str] | None = None):
        return self.agent.process(
            self.prepare_agent_request(question, topic_ids=topic_ids)
        )
