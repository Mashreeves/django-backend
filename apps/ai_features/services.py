"""AI Engine Services: Recommendations, Semantic Search, Demand Forecasting, Auto-Categorization & Chatbot."""

import math
import re
import time
from collections import Counter, defaultdict
from datetime import timedelta

from django.conf import settings
from django.db.models import Count, Q
from django.utils import timezone

from apps.catalog.models import Book, Category
from apps.circulation.models import Fine, Loan, Reservation
from apps.common.exceptions import ResourceNotFoundError
from apps.members.models import Member

from .models import AIInteractionLog, ChatMessage, ChatSession

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for", "of", "with", "by", "from",
    "is", "are", "was", "were", "be", "been", "being", "about", "book", "books", "please", "find",
    "show", "me", "i", "want", "looking", "need", "some", "any", "that", "this", "it", "do", "you",
    "have", "can", "get", "give", "what", "which", "how", "many", "there", "all",
}

SYNONYM_MAP = {
    "ai": ["artificial", "intelligence", "machine", "learning", "neural"],
    "ml": ["machine", "learning", "data", "science", "statistics"],
    "db": ["database", "databases", "sql", "storage", "distributed"],
    "databases": ["database", "sql", "data", "storage", "nosql"],
    "algo": ["algorithm", "algorithms", "structures", "complexity"],
    "algorithms": ["algorithm", "structures", "graph", "sorting", "computing"],
    "coding": ["programming", "software", "code", "engineering", "clean"],
    "software": ["programming", "engineering", "architecture", "code", "agile"],
    "web": ["django", "api", "rest", "http", "backend", "frontend", "python"],
    "python": ["django", "flask", "fastapi", "programming", "scripting"],
    "networking": ["network", "networks", "tcp", "security", "internet"],
    "math": ["mathematics", "calculus", "algebra", "statistics", "probability"],
    "bio": ["biology", "genetics", "anatomy", "ecology"],
    "med": ["medicine", "clinical", "health", "nursing", "pharmacology"],
    "biz": ["business", "economics", "finance", "accounting", "management"],
}

SUBJECT_ONTOLOGY = {
    "Computer Science": {
        "dewey": "004",
        "keywords": {
            "algorithm", "algorithms", "programming", "software", "python", "django", "java",
            "database", "databases", "distributed", "compiler", "operating", "system", "systems",
            "network", "networks", "security", "cybersecurity", "artificial", "intelligence",
            "machine", "learning", "api", "rest", "code", "agile", "computing", "data",
        },
    },
    "Mathematics": {
        "dewey": "510",
        "keywords": {
            "calculus", "algebra", "linear", "geometry", "statistics", "probability",
            "theorem", "proof", "differential", "equations", "number", "mathematics", "discrete",
        },
    },
    "Business & Economics": {
        "dewey": "330",
        "keywords": {
            "economics", "microeconomics", "macroeconomics", "finance", "accounting",
            "management", "marketing", "entrepreneurship", "strategy", "investment", "banking",
        },
    },
    "Engineering": {
        "dewey": "620",
        "keywords": {
            "mechanical", "electrical", "civil", "thermodynamics", "circuits", "robotics",
            "structural", "electronics", "signal", "control", "materials", "engineering",
        },
    },
    "Medicine & Health Sciences": {
        "dewey": "610",
        "keywords": {
            "anatomy", "physiology", "clinical", "nursing", "pharmacology", "pathology",
            "surgery", "medicine", "public", "health", "epidemiology", "diagnosis",
        },
    },
    "Literature & Humanities": {
        "dewey": "800",
        "keywords": {
            "novel", "poetry", "fiction", "drama", "literature", "history", "philosophy",
            "ethics", "sociology", "culture", "african", "writing", "criticism",
        },
    },
    "Law & Governance": {
        "dewey": "340",
        "keywords": {
            "constitution", "constitutional", "law", "legal", "contract", "tort",
            "criminal", "jurisprudence", "statute", "rights", "governance", "court",
        },
    },
}


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in STOPWORDS]


def _expand_tokens(tokens: list[str]) -> Counter:
    weights = Counter()
    for token in tokens:
        weights[token] += 1.0
        for syn in SYNONYM_MAP.get(token, []):
            weights[syn] += 0.5
    return weights


def _book_document_tokens(book: Book) -> list[str]:
    parts = [
        book.title,
        book.title,  # boost title
        book.subtitle,
        book.description,
        book.publisher,
        book.category.name if book.category else "",
        " ".join(book.tags or []),
        " ".join(a.full_name for a in book.authors.all()),
    ]
    return _tokenize(" ".join(parts))


def _cosine_similarity(vec_a: Counter, vec_b: Counter) -> float:
    if not vec_a or not vec_b:
        return 0.0
    common = set(vec_a.keys()) & set(vec_b.keys())
    if not common:
        return 0.0
    dot = sum(vec_a[k] * vec_b[k] for k in common)
    mag_a = math.sqrt(sum(v * v for v in vec_a.values()))
    mag_b = math.sqrt(sum(v * v for v in vec_b.values()))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def _log_ai_call(user, feature: str, input_payload: dict, output_summary: dict, start_ts: float):
    elapsed = round((time.perf_counter() - start_ts) * 1000, 2)
    AIInteractionLog.objects.create(
        user=user if (user and getattr(user, "is_authenticated", False)) else None,
        feature=feature,
        input_payload=input_payload,
        output_summary=output_summary,
        latency_ms=elapsed,
    )


def get_personalized_recommendations(*, user, member: Member | None = None, limit: int = 5) -> dict:
    """Hybrid content-based + collaborative + popularity book recommendation engine."""
    start = time.perf_counter()
    if member is None and user and getattr(user, "is_authenticated", False):
        member = Member.objects.filter(user=user).first()

    books = list(
        Book.objects.select_related("category")
        .prefetch_related("authors")
        .exclude(status__in=[Book.Status.ARCHIVED, Book.Status.MAINTENANCE])
    )
    popularity_counts = dict(
        Loan.objects.values("book_id").annotate(c=Count("id")).values_list("book_id", "c")
    )
    max_pop = max(popularity_counts.values(), default=1)

    borrowed_book_ids = set()
    active_book_ids = set()
    preferred_categories = Counter()
    preferred_authors = Counter()
    profile_terms = Counter()
    collab_scores = Counter()

    if member is not None:
        member_loans = list(
            Loan.objects.filter(member=member).select_related("book", "book__category").prefetch_related("book__authors")
        )
        for loan in member_loans:
            borrowed_book_ids.add(loan.book_id)
            if loan.status in (Loan.Status.ACTIVE, Loan.Status.OVERDUE):
                active_book_ids.add(loan.book_id)
            if loan.book.category_id:
                preferred_categories[loan.book.category_id] += 1
            for author in loan.book.authors.all():
                preferred_authors[author.id] += 1
            profile_terms.update(_book_document_tokens(loan.book))

        # Collaborative filtering: find peers who borrowed any of the same books
        if borrowed_book_ids:
            peer_member_ids = (
                Loan.objects.filter(book_id__in=borrowed_book_ids)
                .exclude(member=member)
                .values_list("member_id", flat=True)
                .distinct()
            )
            peer_books = (
                Loan.objects.filter(member_id__in=peer_member_ids)
                .exclude(book_id__in=borrowed_book_ids)
                .values("book_id")
                .annotate(c=Count("id"))
            )
            for row in peer_books:
                collab_scores[row["book_id"]] = row["c"]

    max_collab = max(collab_scores.values(), default=1)
    scored = []
    for book in books:
        if book.id in active_book_ids:
            continue

        reasons = []
        content_score = 0.0
        if profile_terms:
            doc_vec = Counter(_book_document_tokens(book))
            sim = _cosine_similarity(profile_terms, doc_vec)
            content_score += sim * 0.45
            if sim > 0.15:
                reasons.append("Similar topics to your reading history")

        cat_score = 0.0
        if book.category_id and preferred_categories[book.category_id] > 0:
            cat_score = 0.25
            reasons.append(f"Matches your interest in {book.category.name}")

        author_score = 0.0
        book_author_ids = [a.id for a in book.authors.all()]
        if any(preferred_authors[aid] > 0 for aid in book_author_ids):
            author_score = 0.20
            reasons.append("By an author you previously borrowed")

        collab_score = 0.0
        if collab_scores[book.id] > 0:
            collab_score = 0.25 * (collab_scores[book.id] / max_collab)
            reasons.append("Borrowed by readers with similar tastes")

        pop_score = 0.15 * (popularity_counts.get(book.id, 0) / max_pop)
        avail_bonus = 0.05 if book.available_copies > 0 else 0.0
        already_read_penalty = -0.35 if book.id in borrowed_book_ids else 0.0

        total_score = round(max(0.0, content_score + cat_score + author_score + collab_score + pop_score + avail_bonus + already_read_penalty), 4)
        if not reasons:
            reasons.append("Popular in Kisii University Library" if popularity_counts.get(book.id, 0) > 0 else "Available catalog pick")

        scored.append(
            {
                "book_id": str(book.id),
                "isbn": book.isbn,
                "title": book.title,
                "category": book.category.name if book.category else None,
                "authors": [a.full_name for a in book.authors.all()],
                "available_copies": book.available_copies,
                "score": total_score,
                "reason": "; ".join(reasons),
            }
        )

    scored.sort(key=lambda item: (-item["score"], -item["available_copies"], item["title"]))
    recommendations = scored[:limit]
    strategy = "hybrid_collaborative_content" if profile_terms else "cold_start_popularity"

    _log_ai_call(
        user,
        AIInteractionLog.Feature.RECOMMENDATIONS,
        {"member_id": str(member.id) if member else None, "limit": limit},
        {"strategy": strategy, "count": len(recommendations)},
        start,
    )
    return {
        "member_id": str(member.id) if member else None,
        "strategy": strategy,
        "count": len(recommendations),
        "recommendations": recommendations,
    }


def smart_search_books(*, query: str, limit: int = 10, user=None) -> dict:
    """Natural-language semantic search parsing constraints (availability, year range) + TF-IDF cosine ranking."""
    start = time.perf_counter()
    raw_query = (query or "").strip()
    lower_q = raw_query.lower()

    available_only = any(phrase in lower_q for phrase in ("available", "in stock", "borrow now", "on shelf"))
    year_min = None
    year_max = None

    after_match = re.search(r"(?:after|since|from)\s+((?:19|20)\d{2})", lower_q)
    if after_match:
        year_min = int(after_match.group(1))
    before_match = re.search(r"(?:before|until|prior to)\s+((?:19|20)\d{2})", lower_q)
    if before_match:
        year_max = int(before_match.group(1))

    qs = Book.objects.select_related("category").prefetch_related("authors").exclude(status=Book.Status.ARCHIVED)
    if available_only:
        qs = qs.filter(available_copies__gt=0, status=Book.Status.AVAILABLE)
    if year_min is not None:
        qs = qs.filter(publication_year__gte=year_min)
    if year_max is not None:
        qs = qs.filter(publication_year__lte=year_max)

    books = list(qs)
    query_tokens = _tokenize(raw_query)
    # Remove pure filter words from query tokens
    clean_tokens = [t for t in query_tokens if t not in {"available", "stock", "after", "since", "before", "published"}]
    query_vec = _expand_tokens(clean_tokens or query_tokens)

    # Compute document frequency for IDF weighting
    doc_tokens_map = {}
    df = Counter()
    for book in books:
        toks = _book_document_tokens(book)
        doc_tokens_map[book.id] = toks
        for unique_tok in set(toks):
            df[unique_tok] += 1

    total_docs = max(1, len(books))
    results = []
    for book in books:
        toks = doc_tokens_map[book.id]
        tf = Counter(toks)
        tfidf = Counter({t: count * (1.0 + math.log(total_docs / (1 + df[t]))) for t, count in tf.items()})
        sim = _cosine_similarity(query_vec, tfidf)

        # Direct substring boost for exact title/author/ISBN phrases
        title_lower = book.title.lower()
        phrase_boost = 0.0
        if raw_query and lower_q in title_lower:
            phrase_boost = 0.45
        elif any(tok in title_lower for tok in clean_tokens):
            phrase_boost = 0.15

        score = round(min(1.0, sim + phrase_boost), 4)
        matched_terms = sorted(set(query_vec.keys()) & set(tf.keys()))
        if score > 0 or not clean_tokens:
            results.append(
                {
                    "book_id": str(book.id),
                    "isbn": book.isbn,
                    "title": book.title,
                    "subtitle": book.subtitle,
                    "category": book.category.name if book.category else None,
                    "authors": [a.full_name for a in book.authors.all()],
                    "publication_year": book.publication_year,
                    "available_copies": book.available_copies,
                    "shelf_location": book.shelf_location,
                    "relevance_score": score,
                    "matched_terms": matched_terms,
                }
            )

    results.sort(key=lambda r: (-r["relevance_score"], -r["available_copies"], r["title"]))
    sliced = results[:limit]
    parsed_intent = {
        "available_only": available_only,
        "year_min": year_min,
        "year_max": year_max,
        "keywords": clean_tokens,
    }
    _log_ai_call(
        user,
        AIInteractionLog.Feature.SMART_SEARCH,
        {"query": raw_query, "limit": limit},
        {"matches": len(sliced), "parsed_intent": parsed_intent},
        start,
    )
    return {
        "query": raw_query,
        "parsed_intent": parsed_intent,
        "total_matches": len(results),
        "results": sliced,
    }


def forecast_book_demand(*, horizon_days: int = 30, limit: int = 10, user=None) -> dict:
    """Projects per-book borrowing demand and restocking recommendations using historical loan velocity & waitlists."""
    start = time.perf_counter()
    now = timezone.now()
    d30 = now - timedelta(days=30)
    d90 = now - timedelta(days=90)

    books = list(Book.objects.select_related("category").exclude(status=Book.Status.ARCHIVED))
    loans_30 = dict(Loan.objects.filter(borrowed_at__gte=d30).values("book_id").annotate(c=Count("id")).values_list("book_id", "c"))
    loans_90 = dict(Loan.objects.filter(borrowed_at__gte=d90).values("book_id").annotate(c=Count("id")).values_list("book_id", "c"))
    waitlists = dict(
        Reservation.objects.filter(status__in=[Reservation.Status.PENDING, Reservation.Status.READY])
        .values("book_id")
        .annotate(c=Count("id"))
        .values_list("book_id", "c")
    )

    forecasts = []
    for book in books:
        recent_30 = loans_30.get(book.id, 0)
        recent_90 = loans_90.get(book.id, 0)
        waitlist_count = waitlists.get(book.id, 0)

        # Weighted daily borrow velocity: 65% last-30d velocity + 35% 90d baseline velocity
        daily_rate_30 = recent_30 / 30.0
        daily_rate_90 = recent_90 / 90.0
        blended_daily_rate = (0.65 * daily_rate_30) + (0.35 * daily_rate_90)
        trend_ratio = round((daily_rate_30 / daily_rate_90), 2) if daily_rate_90 > 0 else (1.5 if recent_30 > 0 else 1.0)

        projected_loans = round((blended_daily_rate * horizon_days) + (waitlist_count * 1.25), 2)
        utilization = round(
            ((book.total_copies - book.available_copies) / book.total_copies), 2
        ) if book.total_copies > 0 else 0.0

        # Estimate ideal copy pool: 1 copy per ~2 projected monthly loans + waitlist cover
        target_copies = max(1, math.ceil(projected_loans / 2.0) + waitlist_count)
        recommended_add = max(0, target_copies - book.total_copies)

        if recommended_add >= 2 or waitlist_count >= 2 or (utilization >= 0.9 and recent_30 >= 2):
            urgency = "high"
        elif recommended_add == 1 or waitlist_count == 1 or utilization >= 0.6:
            urgency = "medium"
        else:
            urgency = "low"

        forecasts.append(
            {
                "book_id": str(book.id),
                "isbn": book.isbn,
                "title": book.title,
                "category": book.category.name if book.category else None,
                "total_copies": book.total_copies,
                "available_copies": book.available_copies,
                "utilization_rate": utilization,
                "loans_last_30_days": recent_30,
                "loans_last_90_days": recent_90,
                "active_waitlist": waitlist_count,
                "trend_multiplier": trend_ratio,
                "projected_demand": projected_loans,
                "recommended_additional_copies": recommended_add,
                "restock_urgency": urgency,
            }
        )

    forecasts.sort(key=lambda f: (-f["projected_demand"], -f["active_waitlist"], -f["utilization_rate"]))
    sliced = forecasts[:limit]

    _log_ai_call(
        user,
        AIInteractionLog.Feature.DEMAND_FORECAST,
        {"horizon_days": horizon_days, "limit": limit},
        {"forecasted_books": len(sliced)},
        start,
    )
    return {
        "horizon_days": horizon_days,
        "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "forecasts": sliced,
    }


def auto_categorize_book(
    *,
    title: str,
    description: str = "",
    tags: list[str] | None = None,
    apply_to_book_id=None,
    user=None,
) -> dict:
    """Classifies a book into the best matching library Category with confidence score & suggested tags."""
    start = time.perf_counter()
    raw_text = " ".join([title or "", description or "", " ".join(tags or [])])
    input_tokens = _tokenize(raw_text)
    expanded_vec = _expand_tokens(input_tokens)
    token_set = set(expanded_vec.keys())

    candidates = []
    # 1. Score existing DB categories (by category name/description + centroid of books in category)
    db_categories = list(Category.objects.prefetch_related("books").all())
    seen_names = set()
    for cat in db_categories:
        seen_names.add(cat.name.lower())
        cat_tokens = _tokenize(f"{cat.name} {cat.description}")
        for b in cat.books.all()[:20]:
            cat_tokens.extend(_tokenize(f"{b.title} {' '.join(b.tags or [])}"))
        cat_vec = _expand_tokens(cat_tokens)
        sim = _cosine_similarity(expanded_vec, cat_vec)

        # Also boost using ontology if category name matches an ontology topic
        for ont_name, ont_info in SUBJECT_ONTOLOGY.items():
            if any(w in cat.name.lower() for w in ont_name.lower().split()):
                overlap = len(token_set & ont_info["keywords"])
                sim += min(0.5, overlap * 0.12)

        if sim > 0:
            candidates.append(
                {
                    "category_id": str(cat.id),
                    "category_name": cat.name,
                    "dewey_code": cat.dewey_code or "",
                    "exists_in_catalog": True,
                    "score": round(min(0.99, sim), 4),
                }
            )

    # 2. Score built-in academic ontology for categories not yet created in DB
    for ont_name, ont_info in SUBJECT_ONTOLOGY.items():
        if ont_name.lower() in seen_names:
            continue
        overlap = len(token_set & ont_info["keywords"])
        if overlap > 0:
            score = round(min(0.95, 0.25 + overlap * 0.14), 4)
            candidates.append(
                {
                    "category_id": None,
                    "category_name": ont_name,
                    "dewey_code": ont_info["dewey"],
                    "exists_in_catalog": False,
                    "score": score,
                }
            )

    candidates.sort(key=lambda c: -c["score"])
    if not candidates:
        candidates = [
            {
                "category_id": None,
                "category_name": "General Reference",
                "dewey_code": "000",
                "exists_in_catalog": False,
                "score": 0.35,
            }
        ]

    top = candidates[0]
    suggested_tags = [tok for tok, _ in Counter(input_tokens).most_common(5)]
    applied = False

    if apply_to_book_id:
        book = Book.objects.filter(pk=apply_to_book_id).first()
        if book is None:
            raise ResourceNotFoundError("Target book not found.", code="BOOK_NOT_FOUND")
        if top["category_id"]:
            cat_obj = Category.objects.get(pk=top["category_id"])
        else:
            cat_obj, _ = Category.objects.get_or_create(
                name=top["category_name"],
                defaults={"dewey_code": top["dewey_code"]},
            )
            top["category_id"] = str(cat_obj.id)
            top["exists_in_catalog"] = True
        book.category = cat_obj
        merged_tags = list(dict.fromkeys((book.tags or []) + suggested_tags))[:10]
        book.tags = merged_tags
        book.save(update_fields=["category", "tags", "updated_at"])
        applied = True

    _log_ai_call(
        user,
        AIInteractionLog.Feature.AUTO_CATEGORIZE,
        {"title": title, "apply_to_book_id": str(apply_to_book_id) if apply_to_book_id else None},
        {"suggested": top["category_name"], "confidence": top["score"], "applied": applied},
        start,
    )
    return {
        "suggested_category": top,
        "confidence": top["score"],
        "suggested_tags": suggested_tags,
        "alternatives": candidates[1:4],
        "applied_to_book": applied,
    }


def handle_chat_message(*, user, message: str, session_id=None) -> dict:
    """Conversational Library Assistant backed by live catalog, member loans/fines, and library policy rules."""
    start = time.perf_counter()
    if session_id:
        session = ChatSession.objects.filter(pk=session_id, user=user).first()
        if session is None:
            raise ResourceNotFoundError("Chat session not found.", code="CHAT_SESSION_NOT_FOUND")
    else:
        title = (message.strip()[:60] or "Library Assistant Chat")
        session = ChatSession.objects.create(user=user, title=title)

    ChatMessage.objects.create(session=session, role=ChatMessage.Role.USER, content=message)

    lower = message.lower()
    member = Member.objects.filter(user=user).first()
    referenced_books = []
    intent = "general_help"

    if re.search(r"\b(my fines?|fines?|owe|penalty|penalties|m-?pesa|pay fine)\b", lower):
        intent = "check_my_fines"
        if not member:
            reply = "You don't have a library member profile registered yet. Register under /api/v1/members/ to borrow books."
        else:
            unpaid = list(Fine.objects.filter(member=member, status__in=[Fine.Status.UNPAID, Fine.Status.PARTIALLY_PAID]))
            if not unpaid:
                reply = "Good news! You currently have KES 0.00 in unpaid library fines."
            else:
                total = sum((f.balance_due for f in unpaid), start=0)
                reply = (
                    f"You have {len(unpaid)} unpaid fine(s) totaling KES {total:.2f}. "
                    "You can settle them via M-Pesa STK Push at /api/v1/payments/mpesa/stk-push/."
                )

    elif re.search(r"\b(my loans?|borrowed|due date|my books?)\b", lower):
        intent = "check_my_loans"
        if not member:
            reply = "You don't have an active library member profile yet."
        else:
            loans = list(Loan.objects.select_related("book").filter(member=member, status__in=[Loan.Status.ACTIVE, Loan.Status.OVERDUE]))
            if not loans:
                reply = "You have no active book loans at the moment."
            else:
                lines = [
                    f"- '{ln.book.title}' (due {ln.due_date.strftime('%Y-%m-%d')}, status: {ln.status})"
                    for ln in loans
                ]
                referenced_books = [{"book_id": str(ln.book_id), "title": ln.book.title} for ln in loans]
                reply = "Here are your current loans:\n" + "\n".join(lines)

    elif any(w in lower for w in ("recommend", "suggest", "what should i read")):
        intent = "recommend_books"
        rec_data = get_personalized_recommendations(user=user, member=member, limit=3)
        recs = rec_data["recommendations"]
        if not recs:
            reply = "Our catalog doesn't have available books to recommend yet."
        else:
            lines = [f"- '{r['title']}' ({r['available_copies']} available) — {r['reason']}" for r in recs]
            referenced_books = [{"book_id": r["book_id"], "title": r["title"]} for r in recs]
            reply = "Here are my top personalized recommendations for you:\n" + "\n".join(lines)

    elif any(w in lower for w in ("rule", "policy", "how many books", "fine rate", "renew", "hours", "borrow limit")):
        intent = "library_rules"
        cfg = settings.LIBRARY_SETTINGS
        reply = (
            f"Kisii University Library Policy: Default loan period is {cfg['DEFAULT_LOAN_DAYS']} days "
            f"with up to {cfg['DEFAULT_MAX_RENEWALS']} renewals (unless another member is waitlisted). "
            f"Standard student borrow limit is {cfg['DEFAULT_MAX_BORROW_LIMIT']} books (Faculty: 10). "
            f"Overdue fine rate is KES {cfg['DAILY_OVERDUE_FINE_KES']:.2f}/day, and reserved copies are held for "
            f"{cfg['RESERVATION_PICKUP_HOURS']} hours."
        )

    elif any(w in lower for w in ("hello", "hi ", "hey", "good morning", "good afternoon")) and len(lower.split()) <= 4:
        intent = "greeting"
        reply = (
            f"Hello {user.full_name}! I'm the Kisii University Library AI Assistant. "
            "Ask me to search books, check your loans or fines, recommend reading material, or explain library policies."
        )

    else:
        intent = "search_books"
        search_res = smart_search_books(query=message, limit=3, user=user)
        matches = search_res["results"]
        if matches and matches[0]["relevance_score"] > 0:
            lines = [
                f"- '{m['title']}' (ISBN {m['isbn']}, {m['available_copies']} copy/copies available, shelf: {m['shelf_location'] or 'Main'})"
                for m in matches
            ]
            referenced_books = [{"book_id": m["book_id"], "title": m["title"]} for m in matches]
            reply = "I found these matching books in the catalog:\n" + "\n".join(lines)
        else:
            reply = (
                "I couldn't find an exact catalog match for that query. Try asking by book title, author, topic "
                "(e.g., 'available books about distributed systems'), or ask about your loans, fines, or library rules."
            )

    assistant_msg = ChatMessage.objects.create(
        session=session,
        role=ChatMessage.Role.ASSISTANT,
        content=reply,
        intent=intent,
        referenced_books=referenced_books,
    )
    session.save(update_fields=["updated_at"])

    _log_ai_call(
        user,
        AIInteractionLog.Feature.CHATBOT,
        {"session_id": str(session.id), "message": message},
        {"intent": intent, "referenced_books": len(referenced_books)},
        start,
    )
    return {
        "session_id": str(session.id),
        "intent": intent,
        "reply": assistant_msg.content,
        "referenced_books": referenced_books,
        "message_id": str(assistant_msg.id),
        "created_at": assistant_msg.created_at,
    }
