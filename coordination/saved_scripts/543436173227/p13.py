from pathlib import Path
p=Path("src/vp/providers/ollama.py"); raw=p.read_bytes().decode("utf-8"); crlf="\r\n" in raw; s=raw.replace("\r\n","\n")
def sub(a,b,n=1):
    global s
    assert s.count(a)==n,(s.count(a),a[:80]); s=s.replace(a,b)
sub('''                data = json.loads(cleaned.strip())
                if isinstance(data, list):
                    return data
            except Exception:
                pass
            return None

        class _SkippedEvidenceCall:''','''                data = json.loads(cleaned.strip())
                if isinstance(data, list) and all(isinstance(item, dict) for item in data):
                    return data
            except Exception:
                pass
            return None

        class _SkippedEvidenceCall:''')
i=s.index('''            parsed_claims = _parse_claims_json(text)
            if parsed_claims is None:
                # 1. One retry allowed on unparseable output''')
j=s.index("        # 2. Every claim sent must come back exactly once, or review fails",i)
s=s[:i]+'''            parsed_claims = _parse_claims_json(text)
            expected_ids = sorted(c["claim_id"] for c in claims_to_review)
            returned_ids = sorted(str(item.get("claim_id", "")) for item in parsed_claims or [])
            if returned_ids != expected_ids:
                # 1. One retry for a reply that is unreadable or not complete. Never a third call.
                problem = (
                    "was not a valid JSON array of objects"
                    if parsed_claims is None
                    else "did not judge every sentence exactly once"
                )
                retry_prompt = (
                    f"{user_prompt}\\n\\nCRITICAL: Your previous response {problem}. "
                    f"Return every claim id exactly once: {', '.join(expected_ids)}. "
                    "Respond ONLY with a valid JSON array of objects with keys: claim_id, status, "
                    "source_ids, quote, note. Do not return prose or markdown formatting."
                )
                retry_text, retry_call = _call_ollama_chat(
                    client,
                    base_url,
                    key,
                    system_prompt,
                    retry_prompt,
                    model,
                    idempotency_key=f"{idempotency_key}:again",
                )
                retry_parsed = _parse_claims_json(retry_text)
                if retry_parsed is not None:
                    text = retry_text
                    call = retry_call
                    parsed_claims = retry_parsed

            if parsed_claims is None:
                raise PipelineFailure(
                    FailureType.INTEGRITY_FAILED,
                    "Evidence review response could not be parsed as a JSON array",
                    {"raw": text, "provider": "ollama_cloud"},
                )

'''+s[j:]
sub('''        reviewed_claims = parsed_claims or []
        expected_ids = {c["claim_id"] for c in claims_to_review}
        returned_ids = [str(item.get("claim_id", "")) for item in reviewed_claims]
        missing_ids = expected_ids - set(returned_ids)
        if missing_ids or len(returned_ids) != len(expected_ids):
''','''        reviewed_claims = parsed_claims or []
        wanted_ids = {c["claim_id"] for c in claims_to_review}
        returned_ids = [str(item.get("claim_id", "")) for item in reviewed_claims]
        missing_ids = wanted_ids - set(returned_ids)
        if missing_ids or len(returned_ids) != len(wanted_ids):
''')
sub('expected {sorted(expected_ids)}, received','expected {sorted(wanted_ids)}, received')
sub('"expected": list(expected_ids),','"expected": list(wanted_ids),')
sub('''            src_ids = tuple(str(x) for x in item.get("source_ids") or [])
            # The sentence''','''            raw_ids = item.get("source_ids")
            src_ids = tuple(str(x) for x in raw_ids) if isinstance(raw_ids, list) else ()
            # The sentence''')
sub('''            search_queries = list(request.queries)
''','''            search_queries = list(request.queries)
            if getattr(request, "is_supplemental", False):
                # Two questions per refused sentence. One nobody searched for stays refused.
                search_queries = search_queries[:MAX_RECHECK_QUERIES]
''')
sub('''def _call_ollama_chat(
    client: ProviderHTTPClient,''','''# The search after a refused sentence is paid, so its size does not grow with the refusals.
MAX_RECHECK_QUERIES = 8


def _call_ollama_chat(
    client: ProviderHTTPClient,''')
p.write_bytes((s.replace("\n","\r\n") if crlf else s).encode("utf-8"))
