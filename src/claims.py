"""Trace the limited claims a question's cited observations can establish."""
import re
from contextlib import closing

SOURCES = {
    "speech": "transcript", "caption": "generated_caption", "ocr": "screen_text",
    "page": "document_text", "object": "object_detection", "track": "object_track",
    "event": "owner_event",
}
STOP = set("a an the at by on with for from of in to was were is are it that they this and about me did do does who what show anyone someone person as".split())
SPEECH = re.compile(
    r"^(?:(?:what|where|when) (?:did|do) (?:they|we|you|he|she|someone) "
    r"(?:say|mention|talk|speak)(?: about)?|what was said(?: about)?|"
    r"(?:find|show me) (?:the )?(?:speech|dialogue|spoken words|transcript)(?: about)?|"
    r"did (?:they|we|you|he|she|anyone|someone) (?:say|mention|talk about))\s+", re.I)
DATE = re.compile(r"^(?:when|(?:on )?what date|(?:in )?what (?:month|year)) (?:was|were) (.+?) (?:filmed|recorded|shot|taped)$", re.I)
VISUAL = re.compile(r"^(?:(?:show me|find) (.+?) (?:on screen|in (?:the )?(?:video|footage))|"
                    r"(?:is|was) there (.+?)(?: on screen)?|(?:which recordings? (?:shows?|contains?)) (.+))$", re.I)
IDENTITY = re.compile(r"^who (.+)$", re.I)
ACTION = re.compile(r"^(?:did|does|do) (?:anyone|someone|somebody|anybody|a person) (.+)$", re.I)


def source_kind(kind):
    return SOURCES.get(kind, kind)


def clean(text):
    return " ".join(text.strip().strip("?!.,").split())


def words(text):
    return re.findall(r"[^\W_]+", text.casefold())


def content(text):
    return [word for word in words(text) if word not in STOP]


def speech_focus(query):
    return SPEECH.sub("", clean(query)).strip() or query


def speech_candidate(query, ranked, *, alternatives=False):
    # An embedding score is a suggestion, never an affirmative answer. Lower
    # scores also need a shared content word and separation from another passage.
    ordered = sorted(ranked, reverse=True)
    if not ordered:
        return []
    score, _, passage = ordered[0]
    if score >= 0.65:
        return ordered[:1]
    focus = set(content(speech_focus(query)))
    if score < 0.40 or len(focus) < 2 or not focus.intersection(content(passage)):
        return []
    other = next((s for s, _, text in ordered[1:] if clean(text).casefold() != clean(passage).casefold()), None)
    if other is None or score - other >= 0.08:
        return ordered[:1]
    if not alternatives:
        return []
    # An explicit question can present competing transcripts for inspection.
    # The single-suggestion search still abstains on this ambiguous margin.
    nearby = []
    distinct = set()
    for item in ordered:
        candidate_score, _, text = item
        if candidate_score < 0.40 or score - candidate_score >= 0.08:
            break
        key = clean(text).casefold()
        if key not in distinct and focus.intersection(content(text)):
            distinct.add(key)
            nearby.append(item)
            if len(nearby) == 3:
                break
    return nearby if len(nearby) >= 2 else []


def label(text):
    return re.sub(r"^(?:the|a|an)\s+", "", clean(text), flags=re.I).strip('“”"')


def order_request(query):
    text = clean(query)
    pair = re.fullmatch(r"(?:which|what) (?:came|appeared|was seen) first[, ]+(.+?) or (.+)", text, re.I)
    if pair:
        return label(pair[1]), label(pair[2]), "either"
    if re.match(r"^(?:who|when|where|why|how|what did|what was)\b", text, re.I):
        return None
    pair = re.fullmatch(
        r"(?:(?:(?:which|what) (?:recordings?|videos?|clips?) (?:shows?|contains?|has|have)|"
        r"(?:show me|find)(?: (?:recordings?|videos?|clips?) (?:showing|with))?|did) )?"
        r"(.+?)(?: (?:appeared?|was seen|is seen|comes?|came))? (before|after) (.+)", text, re.I)
    if pair:
        return label(pair[1]), label(pair[3]), "a_first" if pair[2].casefold() == "before" else "b_first"
    return None


def citation(row):
    fields = ("id", "recording", "kind", "start", "end", "text", "original", "reviewed",
              "source_kind", "review_state")
    return {**{k:row[k] for k in fields},
            "detail":{k:v for k,v in row["detail"].items() if k in ("frame_id", "bbox", "page", "stream", "citations")}}


def claim(kind, status, basis, supported=(), related=(), **details):
    return {"kind":kind, "status":status, "basis":basis, "citation_ids":[r["id"] for r in supported],
            "related_citation_ids":[r["id"] for r in related], **details}


def response(claims, rows, *, complete=None, **extra):
    citations = {r["id"]:citation(r) for r in rows}
    if complete is None:
        complete = bool(claims) and all(c["status"] == "supported" for c in claims)
    status = "supported" if complete else "related_passages" if citations else "insufficient_evidence"
    return {"status":status, "claims":claims, "citations":list(citations.values()), **extra}


def order_answer(root, request):
    import sequence
    a, b, direction = request
    comparison = sequence.compare(root, a, b)
    claims, citations = [], []
    for row in comparison["results"]:
        result = row["status"]
        supports = result == direction or direction == "either" and result in ("a_first", "b_first", "tied")
        pair = [row[k] for k in ("a", "b") if row[k]]
        claims.append(claim("object_order", "supported" if supports else "unsupported",
                            "First sampled object observations in this recording.",
                            pair if supports else (), () if supports else pair,
                            recording=row["recording"], observed_order=result))
        if supports:
            citations.extend(pair)
    return response(claims, citations, complete=any(c["status"]=="supported" for c in claims),
                    comparison=comparison)


def passages(root, focus, *, kinds=(), broad=False):
    """Rank effective published text, collapsing repeated samples before limiting."""
    import catalog
    tokens = list(dict.fromkeys(content(focus))) if broad else words(focus)
    if not tokens or not (root/"catalog.sqlite").exists():
        return []
    phrase = " OR ".join(f'"{w}"' for w in tokens) if broad else '"' + " ".join(tokens) + '"'
    # Tracks repeat object labels created before subsequent owner corrections.
    where = " e.kind IN (" + ",".join("?" for _ in kinds) + ")" if kinds else " e.kind <> 'track'"
    with closing(catalog.connect(root)) as db:
        query = """WITH hits AS (SELECT e.*, w.rank AS rank FROM (""" + catalog.SELECT + """) e
            JOIN words w ON w.id=e.id WHERE words MATCH ? AND """ + where + """),
            grouped AS (SELECT *, row_number() OVER (PARTITION BY recording,kind,lower(trim(text)),reviewed
                ORDER BY rank,start,id) AS sample FROM hits)
            SELECT * FROM grouped WHERE sample=1 ORDER BY rank,reviewed DESC,start,id LIMIT 100"""
        return [catalog.unpack(r) for r in db.execute(query,(phrase,*kinds))]


def shortlist(rows, limit=5):
    chosen, seen = [], set()
    for row in rows:
        key = (row["recording"],row["kind"],tuple(words(row["text"])),row["reviewed"])
        if key not in seen:
            chosen.append(row)
            seen.add(key)
        if len(chosen)==limit:
            break
    return chosen


def date_answer(root, focus):
    import catalog
    import filming_dates
    import history
    claims, citations = [], []
    tokens = words(label(focus))
    if not tokens:
        return response([claim("filming_date","unsupported","A title is required to locate the recording.")],[])
    phrase = '"' + " ".join(tokens) + '"'
    with closing(catalog.connect(root)) as db:
        db.execute("BEGIN")
        matches = db.execute(catalog.SELECT + """
            JOIN words w ON w.id=e.id WHERE words MATCH ? AND e.kind IN ('ocr','event')
            ORDER BY e.recording,e.start,e.id""", (phrase,))
        current, seen = None, set()
        for row in matches:
            anchor = catalog.unpack(row)
            recording = anchor["recording"]
            if recording != current:
                current = recording
                decisions = filming_dates.saved_decisions(db,recording)
                seen.clear()
                spoken_dates = [catalog.unpack(r) for r in db.execute(catalog.SELECT + """
                    WHERE e.recording=? AND e.kind='speech'
                    AND coalesce(c.text,e.original) GLOB '*[12][0-9][0-9][0-9]*'
                    ORDER BY e.start,e.id LIMIT 2""",(recording,))]
            # Collapse repeated titles only after finding the decisions covering
            # this particular moment, including uncovered appearances.
            coverage = tuple(i for i,d in enumerate(decisions) if not d.get("interval") or
                             d["interval"]["start"] <= anchor["start"] < d["interval"]["end"] and
                             anchor["end"] <= d["interval"]["end"])
            if coverage in seen:
                continue
            seen.add(coverage)
            support, status, bounds = history.film_month(db,anchor,[decisions[i] for i in coverage])
            sources = {r["id"]:r for item in support for r in item["sources"]}
            evidence = list(sources.values())
            related = [anchor] if support else [anchor,*spoken_dates]
            basis = {"reviewed":"Owner-reviewed filming month at this title observation.",
                     "filming_source_changed":"A source used for the filming month has since been corrected.",
                     "conflicting_filming_dates":"Different reviewed filming months cover this title observation.",
                     "missing_filming_date":"No reviewed filming month covers this title observation."}[status]
            details = {"recording":recording,"review_outcome":status,"anchor":anchor["id"]}
            if bounds:
                details.update(precision="month",month=bounds[0][:7],parts=decisions[coverage[0]]["parts"])
            claims.append(claim("filming_date","supported" if bounds else "unsupported",basis,
                                evidence if bounds else (), related if bounds else related+evidence,
                                **details))
            citations.extend(related+evidence)
    if not claims:
        claims.append(claim("filming_date","unsupported","No titled passage with a reviewed filming month was found."))
    return response(claims,citations)


def action_supported(predicate, row):
    # Restrict positive action claims to short, complete owner-reviewed visual
    # descriptions with an explicit human subject. Optional/negated/quoted
    # predicates, a name near the frame, and dialogue do not bind an actor.
    if not row["reviewed"] or row["kind"] not in ("caption","event"):
        return False
    text = row["text"].strip().rstrip(".!")
    subject = r"(?:a|an|the|one) (?:person|adult|child|man|woman|boy|girl)|someone|somebody"
    match = re.fullmatch(r"(?:"+subject+r")\s+(.+)",text,re.I)
    if not match or re.search(r"\b(?:not|never|no|if|would|should|could|might|may|will|pretends?|pretended)\b|n['’]t\b",text,re.I):
        return False
    actual = clean(match[1]).casefold().split()
    wanted = clean(predicate).casefold().split()
    if actual == wanted:
        return True
    if not wanted or actual[1:] != wanted[1:]:
        return False
    verb = wanted[0]
    # Only derive transparent regular forms from the requested base verb.
    forms = {verb+"s", verb+("d" if verb.endswith("e") else "ed")}
    if re.search(r"[^aeiou]y$",verb):
        forms.update((verb[:-1]+"ies",verb[:-1]+"ied"))
    if re.search(r"(?:sh|ch|ss|x)$",verb):
        forms.add(verb+"es")
    return actual[0] in forms


def answer(root, query):
    import catalog
    text = clean(query)
    if not text:
        raise ValueError("empty query")
    if not (root/"catalog.sqlite").exists():
        return response([claim("passage","unsupported","No published evidence is available.")],[])
    if SPEECH.match(text):
        focus = speech_focus(text)
        topic = label(focus) if " about " in text.casefold() else focus
        rows = shortlist(passages(root, topic, kinds=("speech",)))
        if rows:
            claims = [claim("spoken_passage","supported","The transcript contains the search phrase.",rows)]
            if re.match(r"^did\b",text,re.I):
                claims.append(claim("spoken_assertion","unsupported","Check whether the speaker affirmed, quoted or denied the wording.",related=rows))
            return response(claims,rows)
        rows = catalog.semantic(root, text, speech_only=True, alternatives=True)
        basis = ("Several transcripts could fit. Compare the quoted passages." if len(rows) > 1
                 else "Possible spoken match. Check the quoted transcript.")
        return response([claim("spoken_passage","unsupported",basis,
                               related=rows)],rows)
    if match := DATE.fullmatch(text):
        return date_answer(root,match[1])
    if order := order_request(text):
        return order_answer(root,order)
    if match := VISUAL.fullmatch(text):
        focus = label(next(v for v in match.groups() if v))
        detections = passages(root,focus,kinds=("object",))
        found = shortlist(r for r in detections if words(r["text"])==words(focus))
        captions = passages(root,focus,kinds=("caption",))
        wanted = set(content(focus))
        if not captions and len(wanted) >= 2:
            captions = [r for r in passages(root,focus,kinds=("caption",),broad=True)
                        if wanted.issubset(content(r["text"]))]
        rows = shortlist([*found,*detections,*captions])
        mentions = [] if found else shortlist(passages(root,focus,kinds=("speech",)))
        return response([claim("object_sighting","supported" if found else "unsupported",
                               "A sampled object detection matches the label." if found else
                               "No sampled object detection matches the label.",found,
                               [r for r in rows if r not in found])],rows,
                        related_mentions=[citation(r) for r in mentions])
    identity, action = IDENTITY.fullmatch(text), ACTION.fullmatch(text)
    focus = (identity or action)[1] if identity or action else text
    rows = passages(root,focus)
    if not rows or identity or action:
        rows += passages(root,focus,broad=True)
    if not rows:
        rows = [r for r in catalog.semantic(root,focus) if r["score"]>=0.5 and r["kind"]!="track"]
    if identity or action:
        supported = shortlist(r for r in rows if action_supported(focus,r))
        related = shortlist((r for r in rows if r not in supported), 5-len(supported)) if len(supported)<5 else []
        hits = supported+related
        claims = [claim("action","supported" if supported else "unsupported",
                        "An owner-reviewed description explicitly states the action." if supported else
                        "The retrieved passages do not establish the action.",supported,related)]
        if identity:
            claims.append(claim("actor_identity","unsupported","The action has no linked, reviewed actor identity.",related=hits))
        return response(claims,hits)
    rows = shortlist(rows)
    detected = [r for r in rows if r["kind"]=="object" and words(r["text"])==words(label(text))]
    if detected:
        return response([claim("object_sighting","supported","A sampled object detection matches the label.",detected)],rows)
    return response([claim("passage","unsupported","Retrieved text or descriptions are available for review.",related=rows)],rows)
