"""Fixed source pairs for the new bounded rule paths. No compiler calls."""
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path

from edgm_second.mr_v2.integration import positions, prepare
from edgm_second.mr_v2.rule_cli import RUNTIME


@dataclass(frozen=True)
class Case:
    original: str
    replacement: str
    rejected: str
    category: str | None
    source: str | None = None


CASES = {
    9: Case("add(1, 2)", "add(1)", "int id(int x){return x;} int f(void){return id(1);}", "argument_count"),
    10: Case("return a;", "return b;", "int f(void){return 1;}", None,
             "struct A { int n; }; struct B { int n; };\n"
             "struct A f(void){ struct A a={1}; struct B b={2}; return a; }\n"),
    11: Case("extern int samples[3];\nextern int samples[3];",
             "extern int samples[3];\nextern int samples[4];", "extern int a[2];", "conflicting_array_declarations"),
    12: Case("unsigned int plain;", "unsigned int plain:1;", "int *f(int *p){return &*p;}", "address_of_bitfield"),
    13: Case("int a[n]; goto done;", "goto done; int a[n];", "int f(void){goto a; a: return 0;}",
             "goto_enters_vm_scope"),
    14: Case("case 2: return 2;", "case 1: return 2;", "int f(int x){switch(x){case 1:return 1;}return 0;}",
             "duplicate_case"),
    15: Case("enum { choice = 1 };", "static int choice = 1;",
             "int f(int x){switch(x){case 1:return 1;}return 0;}", "nonconstant_case"),
    16: Case("struct R { int x; };\nstruct R entries[2];",
             "struct R;\nstruct R entries[2];\nstruct R { int x; };", "int array[3];", "incomplete_array_element"),
    17: Case("enum { start = 2 };", "static int start = 2;",
             "static int g=2; int f(void){return g;}", "nonconstant_static_initializer"),
    18: Case("width = 3", "width = 0", "int a[3];", "nonpositive_array_bound"),
    19: Case("short:3", "signed int:3", "int f(void){return _Generic(1, int:2, default:0);}",
             "generic_duplicate_type", "int f(void){return _Generic(1L, int:2, short:3, default:4);}\n"),
    20: Case("struct R { int x; };\nvoid f(void) { (void)&(struct R){0}; }",
             "struct R;\nvoid f(void) { (void)&(struct R){0}; }\nstruct R { int x; };",
             "int f(void){return (int){3};}", "incomplete_compound_literal",
             "struct R { int x; };\nvoid f(void) { (void)&(struct R){0}; }\n"),
    21: Case("int a[1] = {3};", "int a[n] = {3};",
             "int f(void){int a[1]={3}; return a[0];}", "vla_initialization"),
    22: Case("extern _Thread_local int counter;", "extern int counter;",
             "extern int g; int g;", "thread_local_redeclaration"),
    23: Case("int * restrict p", "Fn * restrict p", "int f(int *restrict p){return *p;}",
             "invalid_restrict_type", "typedef int Fn(void);\nint f(int * restrict p) { return p != 0; }\n"),
    24: Case("_Atomic(int)", "_Atomic(const int)", "int g;",
             "invalid_atomic_type", "static _Atomic(int) value;\nint f(void) { return 0; }\n"),
}


def source_for(number):
    folder = Path(__file__).resolve().parents[2] / "src/edgm_second/mr_v2"
    path, = folder.glob(f"v2_{number:02}_*.py")
    module = import_module(f"edgm_second.mr_v2.{path.stem}")
    return CASES[number].source or module.LEGAL_SOURCE


def fixture_plans(number, path, output):
    rule_id = f"V2-{number:02}"
    return [prepare(rule_id, path, RUNTIME, site["offset"], output)
            for site in positions(rule_id, path, RUNTIME)]
