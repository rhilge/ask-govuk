# Decisions log

Each entry: what was chosen, what was rejected, and why. Newest at the bottom.

## 1. Model access: Claude on Amazon Bedrock (eu-west-2)
- **Rejected:** calling the Anthropic API directly.
- **Why:** Bedrock keeps inference inside the AWS account and IAM, which is what a UK public-sector client would require.
- Checked on 2026-12-20: Claude Sonnet 5.5 and Haiku 5.5 are served in the account through EU inference profiles (`eu.anthropic.claude-sonnet-5-5`, `eu.anthropic.claude-haiku-5-5`). Embedding candidates are Titan Text Embeddings v2 and Cohere Embed v4.
- On 2026-12-20 the account could list the 5.x models but not invoke them ("not available for this account"). Default answer model is Claude Haiku 4.5 (`eu.anthropic.claude-haiku-4-5-20251001-v1:0`); Sonnet 4.6 is the comparison model. Invocation also needs the Anthropic use-case form submitted in the Bedrock console.
- **Still to check:** pricing for the chosen models.

## 2. Retrieval: own pipeline (chunk, embed, hybrid search)
- **Rejected:** Bedrock Knowledge Bases.
- **Why:** faster to stand up, but it hides chunking, search and grounding, which are the parts worth understanding and measuring.

## 3. Vector store: Amazon S3 Vectors
- Checked on 2026-12-20: S3 Vectors is available in eu-west-2.
- **Rejected:** a small always-on RDS Postgres with pgvector, which costs about the whole monthly budget (under 10 GBP) on its own; and OpenSearch Serverless, whose minimum monthly cost is higher still.
- **Trade-off:** S3 Vectors does not do keyword search, so the lexical half of hybrid search needs a separate mechanism (to be decided and recorded here).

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

## 9. Abstain threshold: cosine distance 0.70
- On the 40 golden questions, the best hit for every answerable question was at distance 0.53 or lower; four of five refusal questions scored 0.78 or higher. 0.70 sits in that gap.
- The fifth refusal ("UK Income Tax rate in 2035") scored 0.54 because it is close to real tax content, so the prompt, not the threshold, has to refuse it.
- Caveat: the golden questions were written by the author from page titles, so retrieval scores are optimistic. Revisit the threshold as the set grows.

## 10. Hybrid search: BM25 merged with vector results by reciprocal rank fusion
- **Why:** S3 Vectors has no keyword search, and vector-only retrieval found the right page but often missed the chunk holding the answer (chunk hit rate 88.6%).
- **What:** an in-memory BM25 index over the chunk file, merged with the top 20 vector hits using reciprocal rank fusion (k=60). The abstain decision still uses the best vector distance, because BM25 scores are not comparable between questions.
- **Result:** chunk hit rate 88.6% to 97.1%, answers containing the key fact 74.3% to 88.6%, citation correctness 94.3% to 97.1%, no change in refusals, about 0.1 s more latency.
- **Rejected:** OpenSearch for keyword search (cost, see decision 3) and a reranker (to be tried next if the remaining miss matters).
