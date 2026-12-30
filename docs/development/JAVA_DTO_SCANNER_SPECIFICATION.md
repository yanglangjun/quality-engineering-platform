# Java DTO Scanner Specification

## 1. Purpose

Define the first implementation contract for Java DTO/schema discovery in the quality-asset discovery subsystem.

The scanner reads Java source with Tree-sitter. It must not import, compile, build, initialize, or execute the target project. Its output is a reusable, source-backed description of API-facing object schemas.

The first acceptance fixture is the RuoYi Spring Boot 3 source tree, using `SysUser` and its superclass `BaseEntity`.

## 2. Scope

### In scope

- Discover Java class declarations used as DTO/schema candidates.
- Extract fields declared directly by a class.
- Resolve superclass references and preserve inheritance.
- Extract relevant annotations from both field declarations and corresponding getter methods.
- Extract Bean Validation constraints and their source evidence.
- Extract Jackson serialization/deserialization behavior.
- Preserve unknown or unsupported semantics instead of guessing.
- Represent reusable schema assets independently from API operations.

### Out of scope for this increment

- Resolving every Java type in arbitrary dependency graphs.
- Running annotation processors, Lombok, compiler plugins, or application code.
- Inferring runtime behavior from reflection or Spring context.
- Computing API request/response associations (D2).
- Computing version diffs, AI analysis, test generation, or test execution.
- Treating a generated JSON/Markdown report as a substitute for persisted platform quality assets.

## 3. Scanner invariants

1. **Source-only:** parse source text; never build or execute the target project.
2. **Provenance first:** every extracted field and constraint should retain evidence identifying the source file, line range, symbol, and extraction method.
3. **Declared versus effective:** a class's declared fields and its effective inherited field view are different concepts and must not be conflated.
4. **Inheritance is not duplication:** inherited fields retain their declaring class and are not copied into the child's declared-field collection.
5. **Getter annotations count:** relevant Java Bean Validation and Jackson annotations may be placed on getters.
6. **Direction matters:** request deserialization and response serialization are distinct. A single Boolean such as `required` cannot represent all JSON visibility semantics.
7. **Unknown is not false:** when source syntax or annotation semantics are unsupported or ambiguous, preserve an unknown/unsupported state and evidence.
8. **Reusable schemas:** one DTO declaration produces one schema asset; multiple API operations may later reference that asset.
9. **Deterministic output:** identical source revision and scanner version should produce stable schema identities and stable ordering.

## 4. Terminology and field semantics

### Declared fields

Fields whose declarations appear in the class currently being scanned. For `SysUser`, this is the set of 19 business fields declared by `SysUser`.

### Inherited fields

Fields declared by a superclass or interface-like source type and made available through inheritance. For the selected fixture, `BaseEntity` contributes 7 business fields to `SysUser`.

### Effective fields

The inherited view visible on a class after applying the supported inheritance rules. For the selected fixture, the conceptual effective field count is 26 (19 declared + 7 inherited), assuming no field hiding or unsupported conflict is encountered.

**D1 does not compute or emit this projection.** D1 records each class's declared fields and source-backed parent schema references. D2 computes the effective field view from those D1 assets, preserving the original declaring class for every field. It must not mutate the child's declared field list by appending inherited fields.

### JSON direction

Represent at least these independent facts:

- whether a property can be read from JSON input (deserialization/request direction);
- whether a property can be written to JSON output (serialization/response direction);
- whether the property is ignored in both directions;
- whether visibility is explicitly known or unresolved.

The existing `FieldSchema.read_only` / `write_only` flags are not sufficient by themselves to encode every Jackson rule. Before implementation, extend or supplement the model without breaking existing JSON round-trip behavior.

## 5. RuoYi manual acceptance baseline

The baseline below is based on source inspection of:

- `ruoyi-common/src/main/java/com/ruoyi/common/core/domain/entity/SysUser.java`
- `ruoyi-common/src/main/java/com/ruoyi/common/core/domain/BaseEntity.java`

Business fields exclude static constants and `serialVersionUID`.

### 5.1 SysUser declared fields (19)

| Field | Java type | Expected notes |
|---|---|---|
| userId | Long | Declared on SysUser |
| deptId | Long | Declared on SysUser |
| userName | String | Getter: `@Xss`, `@NotBlank`, `@Size(min=0,max=30)` |
| nickName | String | Getter: `@Xss`, `@Size(min=0,max=30)` |
| email | String | Getter: `@Email`, `@Size(min=0,max=50)` |
| phonenumber | String | Getter: `@Size(min=0,max=11)` |
| sex | String | Declared on SysUser |
| avatar | String | Declared on SysUser |
| password | String | Getter: `@JsonProperty(access=WRITE_ONLY)`; input-visible, output-hidden |
| status | String | Declared on SysUser |
| delFlag | String | Declared on SysUser |
| loginIp | String | Declared on SysUser |
| loginDate | Date | Field-level: `@JsonFormat(pattern="yyyy-MM-dd HH:mm:ss")` |
| pwdUpdateDate | Date | Declared on SysUser |
| dept | SysDept | Nested object reference |
| roles | List<SysRole> | Collection element type is SysRole |
| roleIds | Long[] | Array element type is Long |
| postIds | Long[] | Array element type is Long |
| roleId | Long | Declared on SysUser |

### 5.2 BaseEntity declared fields (7)

| Field | Java type | Expected notes |
|---|---|---|
| searchValue | String | `@JsonIgnore`; ignored for JSON input and output |
| createBy | String | Declared on BaseEntity |
| createTime | Date | `@JsonFormat(pattern="yyyy-MM-dd HH:mm:ss")` |
| updateBy | String | Declared on BaseEntity |
| updateTime | Date | `@JsonFormat(pattern="yyyy-MM-dd HH:mm:ss")` |
| remark | String | Declared on BaseEntity |
| params | Map<String,Object> | `@JsonInclude(NON_EMPTY)`; inclusion rule, not a validation constraint |

### 5.3 Expected counts and relationships

- `SysUser` declared business fields: 19.
- `BaseEntity` declared business fields: 7.
- Conceptual `SysUser` effective business fields after D2 projection: 26.
- `SysUser` parent schema reference: `BaseEntity`.
- `searchValue` remains part of the source schema even though Jackson ignores it in JSON.
- `password` remains part of the source schema even though it is write-only for JSON.
- `params` retains its non-empty inclusion rule; do not misclassify it as validation or requiredness.
- `dept`, `roles`, `roleIds`, and `postIds` retain nested/collection type information.

## 6. Annotation extraction contract

### Bean Validation and related validation annotations

The first fixture must recognize the following annotations on fields and getters:

- `@NotBlank`
- `@Size` including named arguments such as `min` and `max`
- `@Email`
- `@Xss` (RuoYi-specific; preserve its annotation identity even if no standardized constraint mapping exists)

For each annotation, preserve:
- fully qualified name when resolvable, otherwise source spelling;
- normalized simple name;
- parsed attributes without discarding original values;
- validation groups and message when explicitly present;
- evidence pointing to the annotation source.

Do not infer `required=true` solely from a non-null Java reference type. For this baseline, `@NotBlank` is evidence of a non-blank constraint; requiredness/nullability normalization must be explicit and documented.

### Jackson annotations

The first fixture must recognize:

- `@JsonProperty(access = JsonProperty.Access.WRITE_ONLY)`
- `@JsonIgnore`
- `@JsonFormat(pattern = ...)`
- `@JsonInclude(JsonInclude.Include.NON_EMPTY)`

Preserve annotation attributes and distinguish:
- property visibility by direction;
- ignore behavior;
- formatting metadata;
- conditional inclusion behavior.

Do not treat `@JsonInclude(NON_EMPTY)` as requiredness, nullability, or validation.

## 7. Evidence contract

Evidence for a field declaration should identify the field declaration. Evidence for a getter annotation should identify the getter/annotation location, not falsely attribute it to the field declaration line.

At minimum, retain:
- `source_type`: Java source;
- `location`: repository-relative source path where possible;
- `extraction_method`: a stable method label (for example, `tree_sitter_java_field`, `tree_sitter_java_getter_annotation`, `tree_sitter_java_inheritance`);
- `line_start` and `line_end`;
- `symbol`: class and field/getter identity;
- `excerpt`: bounded source excerpt.

If a semantic fact is combined from multiple source locations, retain all supporting Evidence entries.

## 8. Model implications

The current technology-neutral model provides `ObjectSchema`, `FieldSchema`, `ValidationConstraint`, `Evidence`, and `parent_schema_refs`.

Before or during scanner implementation, review whether the model needs explicit fields for:
- declaring schema / declaring type;
- declared versus effective field view;
- Java generic/array element type references;
- separate JSON input/output visibility;
- ignored and conditional inclusion states;
- raw annotation identity and attributes;
- unresolved type/annotation diagnostics.

Do not overload `required`, `nullable`, `read_only`, or `write_only` to encode unrelated Jackson semantics. Keep the model technology-neutral where practical and place Java-specific syntax details in adapter metadata.

Any model extension must preserve current `ObjectSchema.to_dict()` / `from_dict()` round-trip behavior and existing positional/API compatibility unless a deliberate migration is reviewed.

## 9. Acceptance tests

The first DTO Scanner implementation is accepted only when tests demonstrate:

1. It discovers `SysUser` and `BaseEntity` as separate reusable schema assets.
2. It reports exactly 19 declared business fields for SysUser and 7 for BaseEntity.
3. It preserves `SysUser -> BaseEntity` inheritance.
4. It preserves declared fields and parent references so D2 can produce a 26-field effective view without losing each field's declaring class.
5. It extracts Getter-level validation annotations for userName, nickName, email, and phonenumber.
6. It extracts `@Xss` without silently dropping an unknown/custom constraint.
7. It identifies password as JSON write-only.
8. It identifies searchValue as JSON-ignored.
9. It retains date formatting for loginDate, createTime, and updateTime.
10. It retains params `NON_EMPTY` inclusion semantics without turning it into a validation constraint.
11. It preserves nested and generic/array type information for dept, roles, roleIds, and postIds.
12. Every extracted fact has source-backed Evidence.
13. Unsupported or ambiguous source constructs produce explicit diagnostics/unknowns, not guessed values.
14. Repeated scans of the same source produce deterministic output.
15. Existing API scanner and schema model tests continue to pass.

## 10. Verification and development workflow

- ChatGPT is the sole implementation and GitHub commit actor.
- Claude Code is a read-only verifier and must not modify tracked files, configuration, dependencies, scripts, or generated source.
- Verify a clean worktree before pulling; stop if local changes exist.
- Run unit tests and source-fixture comparisons after each implementation increment.
- Do not start the RuoYi application for this source-only scanner acceptance.
- Report target SHA, actual HEAD, commands, test counts, baseline comparison, and worktree state.

## 11. Implementation sequence

1. Review and extend the technology-neutral schema model contract.
2. Add focused model tests for declaration provenance and JSON direction/inclusion semantics.
3. Implement Java class/field/getter discovery.
4. Preserve superclass references and declaration provenance; effective-field projection is implemented in D2, not this D1 scanner increment.
5. Implement validation annotation extraction.
6. Implement Jackson annotation extraction.
7. Add the RuoYi manual baseline as fixture-driven tests.
8. Run the full existing test suite and read-only verification.
