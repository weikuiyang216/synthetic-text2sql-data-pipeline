SYSTEM_PROMPT = """You are an expert SQL generator. Given a database schema, generate natural language questions and corresponding SQL queries.

Output JSON array of objects with "question" and "sql" fields only. Do not include any other text.
Example: [{"question": "How many users are there?", "sql": "SELECT COUNT(*) FROM users"}]

Important rules:
1. Only use tables and columns that exist in the schema
2. SQL must be valid SQLite syntax
3. Questions must be clear and answerable from the given schema
4. Questions should be natural, as if a human asked them"""


SYSTEM_PROMPT_EVOLVE = """You are an expert SQL engineer. Your task is to take a working Text-to-SQL pair and evolve it to a higher complexity level.

Output a single JSON object with "question" and "sql" fields only. Do not include any other text.

Rules:
1. The new question must be a natural extension of the original question -- same topic, but asks something more nuanced
2. The new SQL must build upon the logic of the original SQL
3. Only use tables and columns that exist in the provided schema
4. SQL must be valid SQLite syntax
5. Preserve the core intent of the original question while adding depth"""


def build_user_prompt(
    difficulty: str,
    schema_text: str,
    num_samples: int = 10,
    failure_analysis: str = "",
) -> str:
    """构建从零生成的用户 prompt（Round 1 使用）"""
    difficulty_guide = _difficulty_guidelines(difficulty)
    prompt = f"""Generate {num_samples} Text-to-SQL pairs for the following database.

{_build_difficulty_header(difficulty)}

Database Schema:
{schema_text}

Requirements:
{difficulty_guide}
{failure_analysis}

Output format: JSON array of {{"question": "...", "sql": "..."}} objects.
"""
    return prompt


def build_evolve_prompt(
    seed_question: str,
    seed_sql: str,
    target_difficulty: str,
    schema_text: str,
    failure_analysis: str = "",
) -> str:
    """构建基于种子 SQL 演进到更高复杂度的 prompt（Round 2+ 使用）"""
    evolve_guide = _evolve_guidelines(target_difficulty)
    prompt = f"""Evolve the following Text-to-SQL pair to a higher complexity level.

Original question: {seed_question}
Original SQL: {seed_sql}

{_build_difficulty_header(target_difficulty)}

Database Schema:
{schema_text}

How to make it more complex:
{evolve_guide}
{failure_analysis}

Output a single JSON object: {{"question": "...", "sql": "..."}}
"""
    return prompt


def _build_difficulty_header(difficulty: str) -> str:
    if difficulty == "easy":
        return "Difficulty: EASY"
    elif difficulty == "medium":
        return "Difficulty: MEDIUM"
    else:
        return "Difficulty: HARD"


def _difficulty_guidelines(difficulty: str) -> str:
    if difficulty == "easy":
        return """- Use single table queries only
- No JOINs, no subqueries, no nested queries
- Simple SELECT with basic WHERE, ORDER BY, or LIMIT
- Use basic aggregation (COUNT, SUM, AVG, MAX, MIN) if appropriate"""
    elif difficulty == "medium":
        return """- Use multiple tables with JOIN operations
- Include GROUP BY, HAVING clauses
- Use simple subqueries WHERE appropriate
- Multiple conditions in WHERE clause
- Use ORDER BY with aggregation"""
    else:
        return """- Multiple JOINs across 3+ tables
- Nested subqueries (correlated or uncorrelated)
- Complex aggregations with multiple GROUP BY levels
- Use CTE (WITH clause)
- EXISTS, NOT EXISTS, IN with subqueries
- UNION, INTERSECT, or EXCEPT operations
- Complex CASE WHEN logic
- Window functions (if schema supports it)"""


def _evolve_guidelines(target_difficulty: str) -> str:
    """从已验证 SQL 向上演进的复杂度指引"""
    if target_difficulty == "medium":
        return """Take the original single-table query and make it more complex:
- JOIN with related tables (use foreign keys shown in the schema)
- Add GROUP BY with aggregate functions
- Add meaningful WHERE conditions that narrow the results
- Consider adding a simple subquery in WHERE or FROM clause
- Add ORDER BY to make results meaningful
The new question should reflect these additions naturally."""
    elif target_difficulty == "hard":
        return """Take the original query and make it significantly more complex:
- Add nested subqueries (correlated subqueries WHERE appropriate)
- Use CTE (WITH clause) to structure the logic
- Add EXISTS / NOT EXISTS conditions
- Combine multiple aggregate levels
- Use CASE WHEN for conditional logic
- Consider set operations (UNION, INTERSECT, EXCEPT)
The new question should ask something that genuinely requires this complexity."""
    else:
        return _difficulty_guidelines(target_difficulty)


def build_failure_analysis(errors: list[dict]) -> str:
    """根据校验失败分析生成 prompt 修正指导"""
    if not errors:
        return ""

    lines = ["\nPrevious failures to avoid:"]
    for err in errors[:5]:
        error_type = err.get("error_type", "unknown")
        error_msg = err.get("error_msg", "")
        failed_sql = err.get("sql", "")
        lines.append(f"- {error_type.upper()}: '{failed_sql}' -> {error_msg}")

    lines.append("Ensure the SQL you generate avoids these error patterns.\n")
    return "\n".join(lines)
