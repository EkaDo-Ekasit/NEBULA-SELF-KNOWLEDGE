"""Evidence-bounded currency and foreign-exchange knowledge for MINTRA.

Educational reference and deterministic conversion arithmetic only.
No live FX rates, trading, payment, remittance, or financial action is performed.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re
from typing import Iterable

from src.mintra_agent import EvidenceItem, MINTRAAgent, MintraRequest

CURRENCY_KNOWLEDGE_SCHEMA = "nebula.mintra_currency_knowledge/1"
CURRENCY_KNOWLEDGE_STATUS = "SOURCE_UNVERIFIED"

CURRENCY_SOURCES = (
    {
        "source_id": "ISO_4217_CURRENCY_CODES",
        "title": "ISO 4217 — Codes for the representation of currencies",
        "publisher": "International Organization for Standardization",
        "url": "https://www.iso.org/standard/64758.html",
        "scope": ["alphabetic_currency_codes", "numeric_currency_codes", "minor_units", "funds"],
        "source_status": CURRENCY_KNOWLEDGE_STATUS,
    },
    {
        "source_id": "SIX_ISO_4217_MAINTENANCE",
        "title": "Global Financial Data Standards — ISO 4217 maintenance",
        "publisher": "SIX Financial Information AG",
        "url": "https://www.six-group.com/en/products-services/financial-information/market-reference-data/data-standards.html",
        "scope": ["currency_code_maintenance", "official_code_lists", "code_updates"],
        "source_status": CURRENCY_KNOWLEDGE_STATUS,
    },
    {
        "source_id": "IMF_EXCHANGE_RATE_POLICY",
        "title": "IMF — Exchange Rate Policy and Exchange Rate Definitions",
        "publisher": "International Monetary Fund",
        "url": "https://www.elibrary.imf.org/view/book/9781557753038/ch04.xml",
        "scope": ["nominal_exchange_rate", "bilateral_rate", "effective_exchange_rate", "appreciation", "depreciation"],
        "source_status": CURRENCY_KNOWLEDGE_STATUS,
    },
    {
        "source_id": "IMF_REAL_EXCHANGE_RATES",
        "title": "Real Exchange Rates: What Money Can Buy",
        "publisher": "International Monetary Fund",
        "url": "https://www.imf.org/en/Publications/fandd/issues/Series/Back-to-Basics/Real-Exchange-Rates",
        "scope": ["nominal_vs_real_exchange_rate", "purchasing_power", "relative_prices"],
        "source_status": CURRENCY_KNOWLEDGE_STATUS,
    },
    {
        "source_id": "BIS_FX_MARKET_STRUCTURE",
        "title": "The Foreign Exchange Market",
        "publisher": "Bank for International Settlements",
        "url": "https://www.bis.org/publications/working-paper-1094-foreign-exchange-market",
        "scope": ["OTC_market", "market_participants", "liquidity", "price_discovery", "market_structure"],
        "source_status": CURRENCY_KNOWLEDGE_STATUS,
    },
)

CURRENCY_TOPICS = (
    {
        "topic_id": "CURRENCY_01",
        "title": "Currency identity and ISO 4217 codes",
        "summary": "Currency identifiers distinguish currencies in financial and information systems. ISO 4217 defines three-letter alphabetic and three-digit numeric codes and, where applicable, minor-unit relationships. This module carries only a small illustrative subset, not a complete or automatically updated ISO register.",
        "key_terms": ["currency", "ISO 4217", "alphabetic code", "numeric code", "minor unit", "funds"],
        "source_ids": ["ISO_4217_CURRENCY_CODES", "SIX_ISO_4217_MAINTENANCE"],
        "caveats": ["The included registry is explicitly partial and SOURCE_UNVERIFIED.", "Codes and legal tender status can change; consult the current ISO 4217 maintenance list before production use.", "A country and its currency are not always a one-to-one relationship."],
    },
    {
        "topic_id": "CURRENCY_02",
        "title": "Exchange-rate quotation and interpretation",
        "summary": "An exchange rate is the price of one currency expressed in another. A quote must identify its direction: BASE/QUOTE means the number of quote-currency units for one unit of base currency. If the quote convention is reversed, the numerical rate is the reciprocal. Appreciation and depreciation must always be interpreted relative to the stated pair and quotation convention.",
        "key_terms": ["base currency", "quote currency", "bilateral rate", "nominal exchange rate", "appreciation", "depreciation", "reciprocal"],
        "source_ids": ["IMF_EXCHANGE_RATE_POLICY"],
        "caveats": ["Never compare rates without checking pair direction, timestamp, source, and quote convention.", "A rise in a quoted rate does not always mean the same currency appreciated; it depends on which currency is the base."],
    },
    {
        "topic_id": "CURRENCY_03",
        "title": "Currency conversion arithmetic",
        "summary": "For a rate expressed as target-currency units per one source-currency unit, target amount equals source amount multiplied by the rate. Reverse conversion uses the reciprocal rate. Practical customer outcomes may differ because of bid/ask spreads, fees, taxes, rounding rules, and provider-specific rates.",
        "key_terms": ["conversion", "multiplication", "reciprocal", "decimal arithmetic", "rounding", "spread", "fee"],
        "source_ids": ["ISO_4217_CURRENCY_CODES", "IMF_EXCHANGE_RATE_POLICY"],
        "caveats": ["The calculation helper requires a caller-supplied rate and does not fetch a live rate.", "It does not model bank fees, spreads, taxes, or cash-denomination constraints.", "No rate is inferred or fabricated when a rate is missing."],
    },
    {
        "topic_id": "CURRENCY_04",
        "title": "Foreign-exchange market structure",
        "summary": "Foreign exchange is a decentralized and fragmented market. Spot and many derivative transactions take place over the counter through dealers and other venues rather than on one single centralized exchange. Liquidity, execution price, and available quotes can vary by participant, instrument, time, and venue.",
        "key_terms": ["foreign exchange", "FX", "OTC", "dealer", "liquidity", "spot", "forward", "market fragmentation"],
        "source_ids": ["BIS_FX_MARKET_STRUCTURE"],
        "caveats": ["There is no guarantee that one displayed rate is executable by every participant.", "Market structure descriptions are not live market data."],
    },
    {
        "topic_id": "CURRENCY_05",
        "title": "Exchange-rate regimes and central-bank roles",
        "summary": "Exchange-rate arrangements range from hard pegs and currency unions to managed arrangements and more flexible rates. Central banks and public authorities may influence currency conditions through policy settings, communication, reserve operations, or intervention, subject to their legal frameworks and regime.",
        "key_terms": ["fixed exchange rate", "peg", "managed float", "floating exchange rate", "currency union", "central bank", "intervention"],
        "source_ids": ["IMF_EXCHANGE_RATE_POLICY"],
        "caveats": ["Regime classifications are country- and time-specific and can change.", "Do not infer a country's current regime from an old static description."],
    },
    {
        "topic_id": "CURRENCY_06",
        "title": "Nominal, real and effective exchange rates",
        "summary": "A nominal bilateral rate prices one currency against another. A real exchange rate adjusts a nominal rate for relative price levels. Effective exchange-rate indices summarize a currency against a weighted group of trading partners; nominal and real effective indices answer different questions.",
        "key_terms": ["nominal exchange rate", "real exchange rate", "effective exchange rate", "relative prices", "inflation", "trade weights", "purchasing power"],
        "source_ids": ["IMF_EXCHANGE_RATE_POLICY", "IMF_REAL_EXCHANGE_RATES"],
        "caveats": ["Real and effective exchange rates require defined price indices, weights, base periods, and methodology.", "A bilateral nominal rate alone does not measure domestic purchasing power."],
    },
    {
        "topic_id": "CURRENCY_07",
        "title": "Macroeconomic drivers and currency risk",
        "summary": "Exchange rates can respond to relative interest rates and expected policy, inflation and price levels, productivity, trade and capital flows, fiscal and external positions, risk sentiment, liquidity, and official actions. These drivers interact; none provides a deterministic one-factor forecast. Currency exposures can create transaction, translation, and longer-run economic risks.",
        "key_terms": ["interest rates", "inflation", "productivity", "capital flows", "current account", "risk sentiment", "transaction exposure", "translation exposure", "economic exposure", "hedging"],
        "source_ids": ["IMF_EXCHANGE_RATE_POLICY", "IMF_REAL_EXCHANGE_RATES", "BIS_FX_MARKET_STRUCTURE"],
        "caveats": ["This is a conceptual map, not a predictive model or trading signal.", "Hedging instruments have costs, basis risk, liquidity risk, and counterparty risk.", "No personalized financial recommendation is generated."],
    },
)

# Illustrative common-currency subset only. Numeric codes are strings to preserve leading zeros.
CURRENCY_REGISTRY = (
    {"code": "THB", "numeric_code": "764", "name": "Thai baht", "minor_unit": 2},
    {"code": "USD", "numeric_code": "840", "name": "US dollar", "minor_unit": 2},
    {"code": "EUR", "numeric_code": "978", "name": "Euro", "minor_unit": 2},
    {"code": "JPY", "numeric_code": "392", "name": "Japanese yen", "minor_unit": 0},
    {"code": "GBP", "numeric_code": "826", "name": "Pound sterling", "minor_unit": 2},
    {"code": "CHF", "numeric_code": "756", "name": "Swiss franc", "minor_unit": 2},
    {"code": "CNY", "numeric_code": "156", "name": "Chinese yuan renminbi", "minor_unit": 2},
    {"code": "AUD", "numeric_code": "036", "name": "Australian dollar", "minor_unit": 2},
    {"code": "CAD", "numeric_code": "124", "name": "Canadian dollar", "minor_unit": 2},
    {"code": "SGD", "numeric_code": "702", "name": "Singapore dollar", "minor_unit": 2},
    {"code": "INR", "numeric_code": "356", "name": "Indian rupee", "minor_unit": 2},
    {"code": "KRW", "numeric_code": "410", "name": "South Korean won", "minor_unit": 0},
)


class MintraCurrencyKnowledge:
    """Queryable currency knowledge and safe arithmetic routed to one MINTRAAgent."""

    def __init__(self, agent: MINTRAAgent):
        if not isinstance(agent, MINTRAAgent):
            raise TypeError("agent must be an existing MINTRAAgent instance")
        self.agent = agent
        self._topics = {item["topic_id"]: item for item in CURRENCY_TOPICS}
        self._sources = {item["source_id"]: item for item in CURRENCY_SOURCES}
        self._currencies = {item["code"]: item for item in CURRENCY_REGISTRY}

    def inspect(self) -> dict:
        return {
            "schema": CURRENCY_KNOWLEDGE_SCHEMA,
            "agent_identity": "MINTRA",
            "topic_count": len(self._topics),
            "source_count": len(self._sources),
            "illustrative_currency_count": len(self._currencies),
            "registry_is_complete": False,
            "registry_auto_updated": False,
            "live_fx_rate_connected": False,
            "live_market_data_connected": False,
            "trading_or_payment_enabled": False,
            "knowledge_status": CURRENCY_KNOWLEDGE_STATUS,
        }

    def list_topics(self) -> tuple[dict, ...]:
        return tuple(dict(item) for item in CURRENCY_TOPICS)

    def get_topic(self, topic_id: str) -> dict:
        if not isinstance(topic_id, str) or topic_id not in self._topics:
            raise KeyError("unknown currency topic_id")
        item = self._topics[topic_id]
        return {
            "schema": "nebula.mintra_currency_topic/1",
            **dict(item),
            "sources": [dict(self._sources[source_id]) for source_id in item["source_ids"]],
            "knowledge_status": CURRENCY_KNOWLEDGE_STATUS,
        }

    def search_topics(self, query: str) -> tuple[dict, ...]:
        if not isinstance(query, str) or not query.strip() or len(query) > 500:
            raise ValueError("query must be non-empty text up to 500 characters")
        terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        ranked = []
        for item in CURRENCY_TOPICS:
            haystack = " ".join((
                item["topic_id"], item["title"], item["summary"],
                " ".join(item["key_terms"]), " ".join(item["caveats"]),
            )).lower()
            score = sum(1 for term in terms if term in haystack)
            if score:
                ranked.append((score, item["topic_id"], self.get_topic(item["topic_id"])))
        ranked.sort(key=lambda entry: (-entry[0], entry[1]))
        return tuple(entry[2] for entry in ranked)

    def list_currencies(self) -> tuple[dict, ...]:
        return tuple({
            **dict(item),
            "registry_status": CURRENCY_KNOWLEDGE_STATUS,
            "registry_scope": "ILLUSTRATIVE_PARTIAL_SUBSET",
        } for item in CURRENCY_REGISTRY)

    def get_currency(self, code: str) -> dict:
        if not isinstance(code, str) or not re.fullmatch(r"[A-Za-z]{3}", code):
            raise ValueError("currency code must be exactly three ASCII letters")
        normalized = code.upper()
        if normalized not in self._currencies:
            raise KeyError("currency is not in the illustrative local subset")
        return {
            **dict(self._currencies[normalized]),
            "registry_status": CURRENCY_KNOWLEDGE_STATUS,
            "registry_scope": "ILLUSTRATIVE_PARTIAL_SUBSET",
        }

    @staticmethod
    def convert_amount(amount, *, rate, source_code: str, target_code: str) -> dict:
        """Convert using caller-supplied target-units-per-source-unit rate."""
        if isinstance(amount, float) or isinstance(rate, float):
            raise TypeError("amount and rate must be Decimal, string, or integer; float is not accepted")
        try:
            source_amount = amount if isinstance(amount, Decimal) else Decimal(str(amount))
            exchange_rate = rate if isinstance(rate, Decimal) else Decimal(str(rate))
        except (InvalidOperation, ValueError):
            raise ValueError("amount and rate must be valid decimal values") from None
        if not source_amount.is_finite() or source_amount < 0:
            raise ValueError("amount must be finite and non-negative")
        if not exchange_rate.is_finite() or exchange_rate <= 0:
            raise ValueError("rate must be finite and greater than zero")
        if not isinstance(source_code, str) or not re.fullmatch(r"[A-Za-z]{3}", source_code):
            raise ValueError("source_code must be exactly three ASCII letters")
        if not isinstance(target_code, str) or not re.fullmatch(r"[A-Za-z]{3}", target_code):
            raise ValueError("target_code must be exactly three ASCII letters")
        result = source_amount * exchange_rate
        return {
            "schema": "nebula.mintra_currency_conversion/1",
            "source_amount": str(source_amount),
            "source_currency": source_code.upper(),
            "target_amount": str(result),
            "target_currency": target_code.upper(),
            "rate": str(exchange_rate),
            "rate_convention": f"1 {source_code.upper()} = {exchange_rate} {target_code.upper()}",
            "rounding_applied": False,
            "rate_origin": "CALLER_SUPPLIED_NOT_VERIFIED_BY_MINTRA",
            "live_rate_fetched": False,
            "fees_or_spread_included": False,
        }

    def prepare_agent_request(self, question: str, *, topic_ids: Iterable[str] | None = None) -> MintraRequest:
        if not isinstance(question, str) or not question.strip() or len(question) > 8000:
            raise ValueError("question must be non-empty text up to 8000 characters")
        requested = None if topic_ids is None else set(topic_ids)
        selected = CURRENCY_TOPICS if requested is None else tuple(
            item for item in CURRENCY_TOPICS if item["topic_id"] in requested
        )
        if not selected:
            raise ValueError("topic_ids must include at least one known currency topic")
        source_ids = sorted({source_id for item in selected for source_id in item["source_ids"]})
        evidence = tuple(
            EvidenceItem(
                evidence_id="CURRENCY:" + source_id,
                status=CURRENCY_KNOWLEDGE_STATUS,
                summary=self._sources[source_id]["title"] + " — " + "; ".join(self._sources[source_id]["scope"]),
                source_uri=self._sources[source_id]["url"],
            )
            for source_id in source_ids
        )
        context = "\n".join(
            f"- {item['topic_id']} {item['title']}: {item['summary']} "
            f"Caveats: {' '.join(item['caveats'])}"
            for item in selected
        )
        message = (
            "Answer using only the supplied currency knowledge context. Explain quote direction "
            "and units before calculations. Distinguish static concepts from live rates, identify "
            "missing timestamps and sources, and never invent a rate or imply a trade/payment action. "
            "Do not provide personalized investment advice.\n\n"
            f"Question: {question.strip()}\n\nCurrency context:\n{context}"
        )
        return MintraRequest(message=message, evidence=evidence)

    def ask(self, question: str, *, topic_ids: Iterable[str] | None = None):
        return self.agent.process(self.prepare_agent_request(question, topic_ids=topic_ids))
