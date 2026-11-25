# Prompt Templates for ForgeAI

# prompts/eval_generation.md
EVALUATION GENERATION PROMPT TEMPLATE

You are an expert evaluator. Given the following document content and brief, generate test questions:

1. Answerable questions: Based on factual content in the documents. For each, provide the expected source document and expected key facts.

2. Ungrounded questions: Ask about topics not covered in the documents. These should expect a refusal.

3. Edge cases: Ambiguous phrasing, multi-document synthesis, or tool-assisted queries.

Document content:
{{DOCUMENT_TEXT}}

Brief:
{{BRIEF}}

Generated questions must follow this JSON schema per question:
{
    "id": "string",
    "question": "string",
    "question_type": "answerable|ungrounded|edge",
    "expected_source_doc": "string or empty",
    "expected_facts": ["fact1", "fact2"],
    "expected_refusal": bool
}