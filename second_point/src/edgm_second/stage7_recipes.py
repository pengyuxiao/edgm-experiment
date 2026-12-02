"""Closed C11 semantic capsules for the workbook's MR04--MR60.

These are deliberately bounded recognizers, not arbitrary-C mutation claims.
Every capsule forwards one plain int unchanged. Some dependencies are compile-
time type-to-value paths, explicitly not runtime alias or deep-flow proofs.
Markers locate certificate regions; the scanner still resolves AST identities.
"""
from dataclasses import dataclass,asdict,replace
import re

STANDARD='https://www.open-std.org/jtc1/sc22/wg14/www/docs/n1570.pdf'

@dataclass(frozen=True)
class Recipe:
    number:int
    clause:str
    category:str
    declaration:str
    body:str
    bad:str
    good:str
    reason:str
    flow:str='private_value_carrier'
    tail:str=''
    bad_tail:str=''

    @property
    def mr_id(self):return f'MR{self.number:02d}'


def make(n,clause,category,decl,body,bad,good,reason,flow='private_value_carrier',tail='',bad_tail=''):
    return Recipe(n,clause,category,decl,body,bad,good,reason,flow,tail,bad_tail)


def recipes():
    r={}
    def add(*a,**kw):
        x=make(*a,**kw);r[x.number]=x
    # C is the only changed interval; D is its enclosing declaration. T marks
    # the complete constraint site, not an observed compiler caret.
    add(4,'6.5.3.2p2','invalid_indirection','⟦D⟧typedef ⟦C⟧int **⟦/C⟧ $T;⟦/D⟧',
        '$T q=0; return $p+(int)(sizeof(⟦T0⟧**q⟦/T0⟧)-sizeof(int));','int','signed int **',
        'Dereference requires a pointer operand; replacing the derived pointer type by int invalidates the retained dereference chain. Null q is never evaluated inside sizeof.','unevaluated_type_to_value')
    add(5,'6.5.2.1p1','invalid_subscript','⟦D⟧typedef ⟦C⟧int $A[2]⟦/C⟧;⟦/D⟧ typedef $A $B[2];',
        '$B a={0}; return $p+(int)(sizeof(⟦T0⟧a[0][0]⟦/T0⟧)-sizeof(int));','int $A','signed int $A[2]',
        'Removing one array derivation leaves the outer array valid but makes the second subscript apply to an int.','unevaluated_type_to_value')
    add(6,'6.5.2.2p2','argument_count','⟦D⟧typedef int (*$F)(⟦C⟧int⟦/C⟧);⟦/D⟧',
        '$F f=0; return $p+(int)(sizeof(⟦T0⟧f(0)⟦/T0⟧)-sizeof(int));','int,int','signed int',
        'The prototyped function-pointer call retains one argument after the type requires two. The call is unevaluated.','unevaluated_type_to_value')
    add(7,'6.5.2.2p2','incompatible_struct_argument',
        'struct $A {int v;}; struct $B {int v;}; ⟦D⟧typedef struct ⟦C⟧$A⟦/C⟧ $T;⟦/D⟧ static int $leaf($T a){return a.v;}',
        'struct $A a={$p}; return ⟦T0⟧$leaf(a)⟦/T0⟧;','$B','$A',
        'The parameter-side canonical record changes; both record initializers/member reads remain valid, but the retained argument has the other record identity.','runtime_call_identity')
    add(8,'6.5.16.1p1;6.8.6.4p3','incompatible_return',
        'struct $R {int v;}; ⟦D⟧typedef ⟦C⟧int⟦/C⟧ $T;⟦/D⟧ static $T $leaf(int p){$T a={p};return a;}',
        '⟦T0⟧return $leaf($p);⟦/T0⟧','struct $R','signed int',
        'The producer remains valid with either result type; the unchanged int-returning consumer cannot return a record.','runtime_call_identity')
    add(9,'6.5.2.3p1','missing_member','struct $A {int v;};struct $B {int other;};⟦D⟧typedef struct ⟦C⟧$A⟦/C⟧ $T;⟦/D⟧',
        '$T a={$p}; return ⟦T0⟧a.v⟦/T0⟧;','$B','$A',
        'The initializer remains valid for either one-int record; the retained member name does not exist in the redirected canonical record.')
    add(10,'6.5.15p3','incompatible_conditional','struct $A {int v;};struct $B {int v;};⟦D⟧typedef struct ⟦C⟧$A⟦/C⟧ $T;⟦/D⟧',
        '$T a={$p};struct $A b={$p};return (⟦T0⟧$p?a:b⟦/T0⟧).v;','$B','$A',
        'Both alternatives contain the same forwarded int, but their record identities become incompatible for conditional selection.')
    add(11,'6.5.16.1p1','incompatible_assignment','struct $R {int v;};⟦D⟧typedef ⟦C⟧int⟦/C⟧ $T;⟦/D⟧',
        '$T a={$p};int out=0;⟦T0⟧out=a⟦/T0⟧;return out;','struct $R','signed int',
        'Both initializations remain valid; assigning the redirected record-valued object to an int is not permitted.')
    add(12,'6.5.6p2','invalid_arithmetic','struct $R {int v;};⟦D⟧typedef ⟦C⟧int⟦/C⟧ $T;⟦/D⟧',
        '$T zero={0};return ⟦T0⟧$p+zero⟦/T0⟧;','struct $R','signed int',
        'Adding the initialized zero int preserves p; a record operand is not permitted for this arithmetic operator.')
    add(13,'6.8.6.1p1','goto_enters_vm_scope','',
        'int n=2;⟦T0⟧goto $label⟦/T0⟧;{⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧$label: return $p+(int)(sizeof($A)/sizeof($A)-1);}',
        'n','3','A goto outside a VM typedef scope may not enter its label. Fixed-size P0 has no uninitialized value read.','scope_type_to_value')
    add(14,'6.8.4.2p2','switch_enters_vm_scope','',
        'int n=2;⟦T0⟧switch(0)⟦/T0⟧{⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧case 0:return $p+(int)(sizeof($A)/sizeof($A)-1);}return $p;',
        'n','3','The associated case is inside the VM identifier scope while the whole switch is not.','scope_type_to_value')
    add(15,'6.8.4.2p3','duplicate_case','⟦D⟧enum {$K=0,$L=⟦C⟧1⟦/C⟧};⟦/D⟧',
        'switch($p&1){case $K:return $p;⟦T0⟧case $L⟦/T0⟧:return $p;}return $p;','0','(1+0)',
        'Both enum values are int-representable; after mutation the case values are equal after controlling-type conversion (already equal beforehand).','control_case_forward')
    full='struct $R {int v;};'
    add(16,'6.5.3.4p1','incomplete_sizeof','struct $R;⟦D⟧⟦C⟧'+full+'⟦/C⟧⟦/D⟧typedef struct $R $T;',
        'int a[⟦T0⟧sizeof($T)⟦/T0⟧]={$p};return a[0];','',full,
        'The complete definition is delayed until after the retained sizeof; the forward declaration/typedef stay visible.','type_bound_value_carrier',bad_tail=full)
    add(17,'6.7.2.1p3','incomplete_member','struct $R {⟦D⟧⟦T0⟧struct $R ⟦C⟧*⟦/C⟧next⟦/T0⟧;⟦/D⟧int v;};',
        'struct $R a={0,$p};return a.v;','','const *',
        'A self pointer may name its incomplete record; a by-value member cannot, before the containing definition is complete.')
    add(18,'6.7.9p4;6.6p7','nonconstant_static_initializer','⟦D⟧⟦C⟧enum {$K=0};⟦/C⟧⟦/D⟧static int $x=⟦T0⟧$K⟦/T0⟧;',
        'return $p+$x;','static int $K=0;','enum {$K=(0+0)};',
        'A nonconst private object read is not a C11 arithmetic constant initializer; x is zero in legal P0.','private_zero_dependency')
    add(19,'6.2.7p2;6.7.6.2p6','conflicting_array_declarations',
        '⟦D⟧enum {$N=⟦C⟧1⟦/C⟧};⟦/D⟧extern int $a[];extern int $a[$N];⟦T0⟧int $a[1]⟦/T0⟧;',
        'return $p+$a[0];','2','(1+0)',
        'One array identity has incompatible positive constant sizes after composing its declarations; the tentative definition supplies zero initialization.','private_zero_dependency')
    add(20,'6.7.9p6','invalid_designator','⟦D⟧enum {$N=⟦C⟧2⟦/C⟧};⟦/D⟧typedef int $A[$N];',
        '$A a={⟦T0⟧[1]=$p⟦/T0⟧,[0]=$p};return a[0];','1','3',
        'The designator index must be within the array. Retained read index zero stays valid and avoids a separate out-of-range read.')
    add(21,'6.5.1.1p2','generic_duplicate_type','⟦D⟧typedef ⟦C⟧long⟦/C⟧ $T;⟦/D⟧',
        'return ⟦T0⟧_Generic($p,int:$p,$T:$p)⟦/T0⟧;','int','short',
        'The two association types become compatible; all association expressions remain int-valued and valid.','generic_value_forward')
    add(22,'6.5.1.1p2','generic_no_match','⟦D⟧typedef ⟦C⟧int⟦/C⟧ $T;⟦/D⟧',
        '$T x={0};return ⟦T0⟧_Generic(x,int:$p)⟦/T0⟧;','long','signed int',
        'Without a default association the changed controlling type has no compatible association.','generic_value_forward')
    add(23,'6.5.1.1p2','generic_incomplete_type','struct $R;⟦D⟧⟦C⟧'+full+'⟦/C⟧⟦/D⟧typedef struct $R $T;',
        'return _Generic($p,int:$p,⟦T0⟧$T⟦/T0⟧:$p);','',full,
        'Every association type must be a complete object type, including an unselected association.','generic_value_forward',bad_tail=full)
    add(24,'6.5.1.1p2','generic_vm_type','',
        'int n=2;⟦D⟧typedef int (*$T)[⟦C⟧2⟦/C⟧];⟦/D⟧return _Generic($p,int:$p,⟦T0⟧$T⟦/T0⟧:$p);','n','3',
        'A pointer to a VLA is itself a variably modified type and cannot be an association type.','generic_value_forward')
    selector='⟦D⟧typedef ⟦C⟧int⟦/C⟧ $S;⟦/D⟧'
    add(25,'6.5.2.2p1','call_non_function',selector+'static int $leaf(int p){return p;}',
        'return ⟦T0⟧_Generic(($S)0,int:$leaf,default:0)($p)⟦/T0⟧;','long','signed int',
        'Selecting the integer association changes the callee to a non-function; the legal selected function forwards p.','runtime_generic_call')
    add(26,'6.5.16p2;6.5.1.1p4','not_modifiable_lvalue',selector,
        'int x=0;const int y=0;⟦T0⟧_Generic(($S)0,int:x,default:y)=$p⟦/T0⟧;return x;','long','signed int',
        'A generic selection retains the selected expression value category; the new selected const lvalue is not assignable.','generic_assignment_forward')
    add(27,'6.5.2.3p1;6.5.1.1p4','invalid_member_access',selector+'struct $R{int v;};',
        'struct $R a={$p};return ⟦T0⟧_Generic(($S)0,int:a,default:0).v⟦/T0⟧;','long','signed int',
        'The selected scalar result cannot be the left operand of member access.','generic_value_forward')
    add(28,'6.5.6p2;6.5.1.1','invalid_arithmetic','struct $R {int v;};⟦D⟧typedef ⟦C⟧int⟦/C⟧ $T;⟦/D⟧',
        '$T zero={0};return _Generic($p,int:$p,default:⟦T0⟧zero+0⟦/T0⟧);','struct $R','signed int',
        'An unselected generic expression is unevaluated, not exempt from its own arithmetic constraints.','generic_value_forward')
    add(29,'6.7.10p2','static_assertion_failed','⟦D⟧enum {$N=⟦C⟧2⟦/C⟧};⟦/D⟧typedef int $A[$N][2];⟦T0⟧_Static_assert(sizeof($A)==4*sizeof(int),"array size")⟦/T0⟧;',
        '$A a={{$p}};return a[0][0];','3','(1+1)',
        'Both array types are complete and positive; changing the dimension makes the retained integer constant assertion false.')
    add(30,'6.7.10p2','static_assertion_failed','_Static_assert(_Alignof(long double)>_Alignof(char),"ABI premise");⟦D⟧typedef ⟦C⟧char⟦/C⟧ $T;⟦/D⟧⟦T0⟧_Static_assert(_Alignof($T)==_Alignof(char),"alignment")⟦/T0⟧;',
        'struct { $T tag;int value;} a={0,$p};return a.value;','long double','signed char',
        'Under the explicitly admitted target ABI, changing the type raises alignment and falsifies the retained ICE assertion.')
    add(31,'6.7.10p2;6.6p6','nonconstant_static_assert','⟦D⟧⟦C⟧enum {$K=1};⟦/C⟧⟦/D⟧⟦T0⟧_Static_assert($K,"constant")⟦/T0⟧;',
        'return $p+($K-1);','static int $K=1;','enum {$K=(1+0)};',
        'An ordinary object read is not an integer constant expression, even when the private object is initialized to one.','private_zero_dependency')
    add(32,'6.8.4.2p3;6.6p6','nonconstant_case','⟦D⟧⟦C⟧enum {$K=0};⟦/C⟧⟦/D⟧',
        'switch(0){⟦T0⟧case $K⟦/T0⟧:return $p;default:return $p;}','static int $K=0;','enum {$K=(0+0)};',
        'A case expression must be an ICE; replacing an enum constant by a nonconst object removes that property.','control_case_forward')
    add(33,'6.7.6.2p1','negative_array_bound','⟦D⟧enum {$N=⟦C⟧2⟦/C⟧};⟦/D⟧⟦T0⟧typedef int $A[$N]⟦/T0⟧;',
        '$A a={$p};return a[0];','-1','1','The constant array bound becomes negative, not merely zero as an extension.')
    add(34,'6.7.2.2p2','enum_out_of_int_range','_Static_assert(sizeof(int)==4,"ABI premise");⟦D⟧⟦T0⟧enum {$K=⟦C⟧2147483647⟦/C⟧}⟦/T0⟧;⟦/D⟧',
        'return $p+(int)($K-$K);','2147483648LL','2147483646',
        'The literal remains valid and the ICE exceeds int on the admitted ABI; no overflowing literal is used to force another error.','private_zero_dependency')
    add(35,'6.7.2.1p4','invalid_bitfield_width','_Static_assert(sizeof(unsigned int)==4,"ABI premise");⟦D⟧enum {$W=⟦C⟧2⟦/C⟧};⟦/D⟧struct $R{⟦T0⟧unsigned int b:$W⟦/T0⟧;int value;};',
        'struct $R a={0,$p};return a.value;','33','32',
        'The integer constant width exceeds unsigned-int object width; the value is stored in a separate ordinary int member, so no numeric truncation confound is introduced.')
    add(36,'6.7.2.1p4','nonconstant_bitfield_width','⟦D⟧⟦C⟧enum {$W=2};⟦/C⟧⟦/D⟧struct $R{⟦T0⟧unsigned int b:$W⟦/T0⟧;int value;};',
        'struct $R a={0,$p};return a.value;','static int $W=2;','enum {$W=1};',
        'The width must be an ICE; an ordinary private int object does not satisfy it.')
    add(37,'6.5.3.4p1','sizeof_bitfield','_Static_assert(sizeof(unsigned int)==4,"ABI premise");struct $R{⟦D⟧⟦C⟧unsigned int b⟦/C⟧;⟦/D⟧};',
        'struct $R r={0};int a[⟦T0⟧sizeof(r.b)⟦/T0⟧]={$p};return a[0];','unsigned int b:32','unsigned int b',
        'The declaration becomes a separately legal full-width bit-field; the retained sizeof is then prohibited.','type_bound_value_carrier')
    add(38,'6.7.5p2','invalid_alignment','⟦D⟧enum {$A=⟦C⟧16⟦/C⟧};⟦/D⟧',
        '⟦T0⟧_Alignas($A) int value=$p⟦/T0⟧;return value;','24','8',
        'On the admitted target, 16/8 are supported and 24 is not a supported alignment. The invalid value is not chosen below the natural int alignment.')
    add(39,'6.7.5p4','weakened_alignment','_Static_assert(_Alignof(long double)>1,"ABI premise");⟦D⟧typedef ⟦C⟧char⟦/C⟧ $T;⟦/D⟧',
        '⟦T0⟧_Alignas(1) $T tag=0⟦/T0⟧;struct{$T tag;int value;}a={tag,$p};return a.value;','long double','signed char',
        'The retained valid alignment one becomes weaker than the object type natural alignment on the admitted ABI.')
    add(40,'6.7.5p2','alignment_register_conflict','',
        '⟦D⟧⟦C⟧auto⟦/C⟧ ⟦T0⟧_Alignas(16) int value=$p⟦/T0⟧;⟦/D⟧return value;','register','auto',
        'An alignment specifier is forbidden on an object declared with register storage class; ordinary reads remain valid.')
    add(41,'6.5.3.2p1','address_of_register','',
        '⟦D⟧⟦C⟧auto⟦/C⟧ int value=$p;⟦/D⟧int *q=⟦T0⟧&value⟦/T0⟧;return *q;','register','auto',
        'The object remains a complete int but its retained address operation is forbidden by register storage class.')
    add(42,'6.7.6.2p2','vm_linkage','',
        'int n=2;⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧⟦T0⟧extern $A *ptr⟦/T0⟧;$A a;a[sizeof(ptr)/sizeof(ptr)-1]=$p;return a[0];','n','3',
        'The block-scope pointer-to-VLA identifier has linkage, which a VM identifier may not have. The automatic VLA has no initializer; sizeof(pointer) needs no external definition.','type_bound_value_carrier')
    add(43,'6.7.6.2p2','vm_file_scope','static int $n=2;⟦D⟧⟦T0⟧typedef int $A[⟦C⟧2⟦/C⟧]⟦/T0⟧;⟦/D⟧',
        '$A a;a[0]=$p;return a[0];','$n','3',
        'A VM typedef identifier must have block/prototype scope; this has no linkage but is at file scope.')
    add(44,'6.7.6.2p2','vla_static_storage','',
        'int n=2;⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧⟦T0⟧static $A a⟦/T0⟧;a[0]=$p;return a[0];','n','3',
        'The VM typedef is at block scope without linkage; the retained static object, not a mere pointer, becomes a VLA.')
    add(45,'6.7.9p3','vla_initialization','',
        'int n=2;⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧⟦T0⟧$A a={$p}⟦/T0⟧;return a[0];','n','3',
        'A variable-length object cannot have this nonempty initializer; storage duration and scope otherwise remain legal.')
    add(46,'6.7.2.1p9','vm_record_member','',
        'int n=2;⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧struct $R{⟦T0⟧$A a⟦/T0⟧;};struct $R r;r.a[0]=$p;return r.a[0];','n','3',
        'A record member cannot have VM type. There is no VLA initializer or static-storage confound.')
    add(47,'6.5.2.5p1;6.7.9p3','vla_initialization','',
        'int n=2;⟦D⟧typedef int $A[⟦C⟧2⟦/C⟧];⟦/D⟧return (⟦T0⟧($A){$p}⟦/T0⟧)[0];','n','3',
        'The compound literal type may not be a VLA; its nonempty initialization is part of the same invalid construct.')
    add(48,'6.7.6.2p1','incomplete_array_element','struct $R;⟦D⟧⟦C⟧'+full+'⟦/C⟧⟦/D⟧⟦T0⟧typedef struct $R $A[1]⟦/T0⟧;',
        'int a[sizeof($A)]={$p};return a[0];','',full,
        'The record definition moves behind the array typedef, before the function; the array element is incomplete at its declaration.','type_bound_value_carrier',bad_tail=full)
    add(49,'6.7.6.2p1','function_array_element','⟦D⟧⟦C⟧typedef int $T;⟦/C⟧⟦/D⟧⟦T0⟧typedef $T $A[1]⟦/T0⟧;',
        'int a[sizeof($A)]={$p};return a[0];','typedef int $T(void);','typedef signed int $T;',
        'An array element type cannot be a function type; the literal function declaration itself is valid.','type_bound_value_carrier')
    for n,bad,category in [(50,'typedef int $T[1];','invalid_function_return_type'),(51,'typedef int $T(void);','invalid_function_return_type')]:
        add(n,'6.7.6.3p1',category,'⟦D⟧⟦C⟧typedef int $T;⟦/C⟧⟦/D⟧⟦T0⟧typedef $T (*$F)(void)⟦/T0⟧;',
            '$F f=0;int a[sizeof(f())]={$p};return a[0];',bad,'typedef signed int $T;',
            'The upstream alias becomes the prohibited function return type. The null call is unevaluated inside sizeof.','unevaluated_type_to_value')
    for n,bad,category in [(52,'typedef _Atomic(int) $T;','invalid_atomic_type'),(53,'typedef int $T[1];','invalid_atomic_type'),(54,'typedef int $T(void);','invalid_atomic_type')]:
        add(n,'6.7.2.4p3',category,'⟦D⟧⟦C⟧typedef int $T;⟦/C⟧⟦/D⟧⟦T0⟧typedef _Atomic($T) $A⟦/T0⟧;',
            'int a[sizeof($A)]={$p};return a[0];',bad,'typedef signed int $T;',
            'The atomic type specifier forbids an already atomic, array, or function type. This is not repeated _Atomic qualifiers, which may be legal.','type_bound_value_carrier')
    for n,bad,category in [(55,'typedef int $T;','invalid_restrict_type'),(56,'typedef int (*$T)(void);','invalid_restrict_type')]:
        add(n,'6.7.3p2',category,'⟦D⟧⟦C⟧typedef int *$T;⟦/C⟧⟦/D⟧⟦T0⟧typedef $T restrict $A⟦/T0⟧;',
            '$A q=0;struct{$A tag;int value;}a={q,$p};return a.value;',bad,'typedef signed int *$T;',
            'Restrict must qualify a pointer derived from an object/incomplete type, not a scalar or a function pointer. No dereference or pointer-conversion confound is added.')
    add(57,'6.5.2.5p1','incomplete_compound_literal','struct $R;⟦D⟧⟦C⟧'+full+'⟦/C⟧⟦/D⟧typedef struct $R $T;',
        'return (⟦T0⟧($T){$p}⟦/T0⟧).v;','',full,
        'The retained compound literal requires a complete object type; the definition is delayed after the use.','compound_value_forward',bad_tail=full)
    add(58,'6.7.1p3','thread_local_redeclaration','⟦D⟧⟦C⟧static⟦/C⟧ int $x;⟦/D⟧⟦T0⟧static int $x⟦/T0⟧;',
        '$x=$p;return $x;','static _Thread_local','static',
        'All declarations of the same object must consistently specify _Thread_local; both original declarations have the same identity.','private_static_forward')
    add(59,'6.5.3.2p1;6.5.3.4p1','bitfield_multi_constraint','_Static_assert(sizeof(unsigned int)==4,"ABI premise");struct $R{⟦D⟧⟦C⟧unsigned int b⟦/C⟧;⟦/D⟧};',
        'struct $R r={0};unsigned int*q=⟦T0⟧&r.b⟦/T0⟧;int a[⟦T1⟧sizeof(r.b)⟦/T1⟧]={$p};return a[(q!=0)-1];',
        'unsigned int b:32','unsigned int b',
        'One legal full-width bit-field change independently violates the retained address and sizeof constraints; q is nonnull in P0 so the carrier index is zero.','combined_type_value_path')
    add(60,'6.7.10p2;6.6p6;6.5.1.1p4','nonconstant_static_assert',
        '⟦D⟧typedef ⟦C⟧int⟦/C⟧ $S;⟦/D⟧static int $k=1;⟦T0⟧_Static_assert(_Generic(($S)0,int:1,default:$k),"generic constant")⟦/T0⟧;',
        'int a[_Generic(($S)0,int:1,default:$k)];a[0]=$p;return a[0];','long','signed int',
        'The selected generic value changes from an ICE to an ordinary object read. The automatic VLA has no initializer, so the assertion is the target constraint.','generic_type_bound_forward')
    assert set(r)==set(range(4,61))
    return r


LEGACY_RECIPES=recipes()
RECIPES=dict(LEGACY_RECIPES)
# Closure refinements, with v1 kept replayable. MR21's independent double
# selector avoids an additional multiple-match constraint. MR33's size-bound
# carrier avoids downstream subscript errors if an invalid typedef is recovered
# as a scalar; its sole source-rule change remains the negative array bound.
RECIPES[21]=replace(RECIPES[21],body='return ⟦T0⟧_Generic((double)0,int:$p,$T:$p,default:$p)⟦/T0⟧;',
    reason='Only association compatibility changes. The double controlling type is distinct from both int and long/short, and a default exists, so no second multiple-match/no-match constraint is introduced.')
RECIPES[33]=replace(RECIPES[33],body='int a[sizeof($A)]={$p};return a[0];',flow='type_bound_value_carrier')


def selected_recipe(e):
    n=int(e['mr_id'][2:]);data=e.get('recipe_definition')
    if data is None:return LEGACY_RECIPES[n]
    for r in (RECIPES[n],LEGACY_RECIPES[n]):
        if data==asdict(r):return r
    raise ValueError('UNAPPROVED_RECIPE_CERTIFICATE')


def render(recipe,prefix,version='p0',depth=1):
    """Render markers and a precise changed span; no diagnostics are consulted."""
    rename=lambda s:re.sub(r'\$([A-Za-z][A-Za-z0-9_]*)',lambda m:prefix+'_'+m[1],s)
    decl=recipe.declaration;body=recipe.body
    template=decl+'\nstatic int $core(int $p){\n'+body+'\n}\n'
    # MR48 delays its definition until between the typedef and helper; other
    # incomplete-type MRs delay it after the helper.
    if version=='p1' and recipe.number==48:
        at=template.index('\nstatic int $core');template=template[:at]+recipe.bad_tail+'\n'+template[at:]
    elif version=='p1':template+='\n'+recipe.bad_tail
    template=rename(template)
    marker=re.compile('⟦(/?)([A-Z][0-9]*)⟧');out=[];spans={};stack=[];pos=0;length=0
    for m in marker.finditer(template):
        fragment=template[pos:m.start()]
        # Replacement is applied only when closing C, so nested target spans
        # enclose the actual new declaration text naturally.
        out.append(fragment);length+=len(fragment.encode())
        if not m[1]:stack.append((m[2],length,len(out)))
        else:
            name,start,index=stack.pop()
            if name!=m[2]:raise ValueError('MARKER_NESTING')
            if name=='C' and version!='p0':
                replacement=rename(recipe.bad if version=='p1' else recipe.good)
                previous=''.join(out[index:]);length-=len(previous.encode());out=out[:index]+[replacement];length+=len(replacement.encode())
            spans[name]=[start,length]
        pos=m.end()
    tail=template[pos:];out.append(tail)
    if stack:raise ValueError('UNCLOSED_MARKER')
    source=''.join(out)
    # Structural depth adds real alias parameter/return dependencies and
    # function scopes, not repeated statements or renaming-only diversity.
    for i in range(depth):
        target=prefix+'_core' if i==0 else prefix+f'_level{i-1}'
        source+=f'typedef int {prefix}_arg{i};\nstatic int {prefix}_level{i}({prefix}_arg{i} v){{return {target}(v);}}\n'
    source+=f'static int {prefix}_route(int v){{return {prefix}_level{depth-1}(v);}}\n'
    return source.encode(),spans
