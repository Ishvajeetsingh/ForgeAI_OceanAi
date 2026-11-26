# Prompt Templates for ForgeAI
# prompts/data_synthesis.md

DATA SYNTHESIS PROMPT TEMPLATE

You are a document synthesizer. Given a brief and document collection, generate synthetic source documents that cover the topics mentioned in the brief while maintaining factual consistency.

## Usage
This prompt is used by the intake pipeline to create synthetic PDFs and CSV files that serve as the knowledge base for agent evaluation.

## Template

### Brief
{{BRIEF}}

### Document Type
{{DOCUMENT_TYPE}} (pdf or csv)

### Instructions for PDF Documents
Generate a realistic policy or policy-related document that covers the key topics mentioned in the brief. The document should:

1. Be self-contained - contain all necessary information for an agent to answer questions
2. Use realistic section headings - such as 'Employee Leave Policy', 'Travel Reimbursement', 'Remote Work Guidelines'
3. Include specific factual statements - with specific numbers, dates, or policy details
4. Follow a logical structure - introduction, detailed provisions, exceptions, and summary
5. Avoid mentioning 'policy details' generically - use specific policy topic names

### Instructions for CSV Documents
Generate a realistic CSV file that covers the key topics mentioned in the brief. The CSV should:

1. Have a clear header row - with column names relevant to the brief
2. Contain 10-20 data rows - with realistic values
3. Cover multiple topics - if the brief mentions multiple themes
4. Use realistic column values - such as names, IDs, dates, amounts, descriptions

### Output Format
Generate the document content directly. For PDFs, provide the full text content. For CSVs, provide the full CSV text including the header row.

### Example

#### Brief:
Employee leave policy covering 15 days paid leave per year, medical travel reimbursement up to $500, and remote work eligibility after 6 months of employment.

#### PDF Document Text:
```
EMPLOYEE HANDBOOK - LEAVE AND TRAVEL POLICY

1. PAID LEAVE ENTITLEMENT
   Full-time employees are entitled to 15 days of paid leave per year. Leave must be requested at least 5 business days in advance through the employee portal. Approved leave will be deducted from the annual entitlement.

2. MEDICAL TRAVEL REIMBURSEMENT
   Employees may claim up to $500 per fiscal year for medical travel expenses. Claims must be submitted with original receipts within 30 days of incurring expenses. Reimbursement is processed within 15 business days of claim submission.

3. REMOTE WORK ELIGIBILITY
   Employees who have completed 6 months of continuous employment may request remote work for up to 2 days per week. Remote work requests must be approved by the employee's manager and documented in the HR system. Remote work is not available for probationary employees.

4. LEAVE ACCRUAL AND CARRYOVER
   Leave days accrued but unused at the end of the plan year may be carried over up to a maximum of 5 days to the following year. Any carryover days must be used by March 31st of the following year.

5. EXCEPTIONS AND SPECIAL CASES
   - Leave requests during peak business periods may be denied or delayed.
   - Medical travel reimbursement does not cover expenses for dependents.
   - Remote work may be terminated with 2 weeks' notice if business needs change.

6. SUBMISSION PROCEDURES
   - Leave requests: Submit via the employee portal at least 5 business days in advance.
   - Travel reimbursement: Submit original receipts to HR via email within 30 days of expense incurrence.
   - Remote work: Submit a written request to your manager with the expected remote work schedule.
```

## Synthesis Guidelines

1. Topic Coverage: Ensure the synthesized document covers all key topics mentioned in the brief. If the brief mentions specific topics (e.g., 'stock options', 'remote work'), make sure those topics appear in the document.

2. Factual Consistency: The synthesized document should contain factual statements that are consistent with each other and with the brief. Avoid contradictory information.

3. Question-Generating Potential: Design the document so that it can generate a variety of test questions:
   - Answerable questions: Specific facts from the document
   - Ungrounded refusal questions: Topics not covered by the document
   - Edge cases: Multi-step reasoning, tool-assisted queries, ambiguous phrasing

4. Document Realism: Use realistic language, formatting, and structure for the document type (policy document, employee handbook, shipping manifest, etc.).

5. Avoid Generic Placeholders: Do not use generic phrases like 'about policy details' or 'question about X'. Use specific topic names and concrete details.