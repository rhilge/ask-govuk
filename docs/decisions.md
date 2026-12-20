# Decisions log

Each entry: what was chosen, what was rejected, and why. Newest at the bottom.

## 1. Model access: Claude on Amazon Bedrock (eu-west-2)
- **Rejected:** calling the Anthropic API directly.
- **Why:** Bedrock keeps inference inside the AWS account and IAM, which is what a UK public-sector client would require.
- **To check before building:** model availability and pricing in eu-west-2.

## 2. Retrieval: own pipeline (chunk, embed, hybrid search)
- **Rejected:** Bedrock Knowledge Bases.
- **Why:** faster to stand up, but it hides chunking, search and grounding, which are the parts worth understanding and measuring.

## 3. Vector store: pgvector on a small RDS Postgres (or S3 Vectors if available in region)
- **Rejected:** OpenSearch Serverless.
- **Why:** its minimum monthly cost is too high for a portfolio project.

## 4. Chunking: by page structure
- Split on h2/h3 within each GOV.UK guide part, keep tables whole, cap sections at 2,000 characters and split only between blocks.
- **Rejected:** fixed-size chunks, which split guidance mid-rule.
- Each chunk keeps its canonical URL (including the guide part), section path and last-updated date, so citations are exact.

## 5. Scope: HMRC `guide` and `answer` formats
- About 370 documents, roughly 1,000 pages once guides are split into parts.
- Source: the public GOV.UK search and content APIs. Content is under the Open Government Licence.
- **Rejected:** `hmrc_manual_section` (86,000 items of internal-facing manuals), which is far too large and not aimed at the public.

## 6. Grounding: answer only from retrieved text
- Cite every claim, abstain below a retrieval score threshold, and check that every cited URL was in the retrieved set.
- **Rejected:** free answers, which cannot be verified.

## 7. Quality: 40 golden questions as a CI release gate
- Includes 5 questions that should be refused.
- **Rejected:** manual spot checks, which give no evidence that a change did not make things worse.

## 8. Cost control
- AWS Budgets alarm, API Gateway throttling, cheaper model for simple questions.
- **Rejected:** an open endpoint, where a viral link could run up a bill.
