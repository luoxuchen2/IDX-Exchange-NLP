import pytest

from fastapi.testclient import TestClient

from week10_api import main
from week10_api.cache import ResponseCache
from week10_api.rate_limiter import RateLimiter
from week10_api.services import NLPServices

from scripts.query_parser import QueryParser
from scripts.schema_validator import SchemaValidator
from scripts.listing_summarizer import ListingSummarizer


@pytest.fixture(autouse=True)
def reset_state(monkeypatch):

    monkeypatch.setattr(
        main,
        "cache",
        ResponseCache()
    )

    monkeypatch.setattr(
        main,
        "rate_limiter",
        RateLimiter()
    )

    monkeypatch.setattr(
        main,
        "services",
        NLPServices()
    )


@pytest.fixture
def client():

    with TestClient(main.app) as test_client:

        yield test_client


@pytest.fixture
def validator():

    return SchemaValidator()


@pytest.fixture
def valid_city(validator):

    assert validator.valid_cities

    return next(iter(
        validator.valid_cities.values()
    ))


@pytest.fixture
def valid_price(validator):

    price = int(
        (validator.price_min + validator.price_max) / 2
    )

    return price


# =====================================
# System tests
# =====================================

def test_root(client):

    response = client.get("/")

    assert response.status_code == 200

    assert "version" in response.json()


def test_health(client):

    response = client.get("/health")

    assert response.status_code == 200

    assert response.json()["status"] == "running"


def test_openapi(client):

    response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert len(paths) >= 11

    assert "/validate-query" in paths

    assert "/compile-sql" in paths


# =====================================
# Query parser tests
# =====================================

def test_parse_query(client, valid_price):

    response = client.post(
        "/parse-query",
        json={
            "query": f"House under ${valid_price}"
        }
    )

    assert response.status_code == 200

    assert (
        response.json()["filters"]["price_max"]
        == valid_price
    )


def test_city_parsing(client, valid_city):

    response = client.post(
        "/parse-query",
        json={
            "query": f"House in {valid_city}"
        }
    )

    assert response.status_code == 200

    assert (
        response.json()["filters"]["city"]
        == valid_city
    )


def test_excluded_amenity():

    parser = QueryParser()

    result = parser.parse(
        "House without a pool"
    )

    assert result["exclude_amenities"] == ["pool"]


def test_minimum_bedrooms():

    parser = QueryParser()

    result = parser.parse(
        "House with at least 3 bedrooms"
    )

    assert result["bedrooms_min"] == 3


# =====================================
# Schema validator tests
# =====================================

def test_valid_filters(validator, valid_price, valid_city):

    valid, errors = validator.validate_query({
        "price_max": valid_price,
        "city": valid_city
    })

    assert valid

    assert errors == []


def test_invalid_city(validator):

    valid, errors = validator.validate_query({
        "city": "Nonexistent Test City XYZ"
    })

    assert not valid

    assert errors


def test_invalid_price(validator):

    valid, errors = validator.validate_query({
        "price_max": validator.price_max + 1
    })

    assert not valid


def test_reversed_price_range(validator):

    valid, errors = validator.validate_query({
        "price_min": validator.price_max,
        "price_max": validator.price_min
    })

    assert not valid


def test_fractional_bedrooms(validator):

    valid, errors = validator.validate_query({
        "bedrooms": 2.5
    })

    assert not valid


def test_half_bathrooms(validator):

    valid, errors = validator.validate_query({
        "bathrooms": 2.5
    })

    assert valid


def test_conflicting_amenities(validator):

    valid, errors = validator.validate_query({
        "amenities": ["pool"],
        "exclude_amenities": ["pool"]
    })

    assert not valid


def test_unsupported_filter(validator):

    valid, errors = validator.validate_query({
        "unknown_filter": "value"
    })

    assert not valid


# =====================================
# Validation endpoint tests
# =====================================

def test_validate_query_endpoint(client, valid_price):

    response = client.post(
        "/validate-query",
        json={
            "query": f"House under ${valid_price}"
        }
    )

    assert response.status_code == 200

    assert response.json()["valid"] is True

    assert response.json()["errors"] == []


def test_validate_invalid_query(client, validator):

    invalid_price = int(validator.price_max) + 1

    response = client.post(
        "/validate-query",
        json={
            "query": f"House under ${invalid_price}"
        }
    )

    assert response.status_code == 200

    assert response.json()["valid"] is False

    assert response.json()["errors"]


def test_parse_invalid_query(client, validator):

    invalid_price = int(validator.price_max) + 1

    response = client.post(
        "/parse-query",
        json={
            "query": f"House under ${invalid_price}"
        }
    )

    assert response.status_code == 422


def test_search_rejects_invalid_filters(client, validator):

    invalid_price = int(validator.price_max) + 1

    response = client.post(
        "/search",
        json={
            "query": f"House under ${invalid_price}",
            "top_k": 5
        }
    )

    assert response.status_code == 422


# =====================================
# SQL compilation tests
# =====================================

def test_compile_sql(client, valid_price):

    response = client.post(
        "/compile-sql",
        json={
            "query": f"House under ${valid_price}"
        }
    )

    assert response.status_code == 200

    result = response.json()

    assert "L_SystemPrice <= %s" in result["sql"]

    assert result["parameters"] == [valid_price]

    assert str(valid_price) not in result["sql"]


def test_sql_injection_rejected(validator):

    parser = QueryParser()

    filters = {
        "city": "' OR 1=1 --"
    }

    with pytest.raises(ValueError):

        parser.to_sql(
            filters,
            validator=validator
        )


def test_invalid_sql_identifier():

    columns = dict(QueryParser.DEFAULT_COLUMNS)

    columns["price"] = "price; DROP TABLE listings"

    with pytest.raises(ValueError):

        QueryParser(columns=columns)


# =====================================
# Structured filtering tests
# =====================================

def test_structured_filtering(valid_price, validator):

    listings = [
        {
            "id": 1,
            "price": valid_price
        },
        {
            "id": 2,
            "price": valid_price + 1000
        }
    ]

    results = main.services.apply_filters(
        listings,
        {"price_max": valid_price}
    )

    assert len(results) == 1

    assert results[0]["id"] == 1


def test_missing_required_price(valid_price):

    results = main.services.apply_filters(
        [{"id": 1, "bedrooms": 3}],
        {"price_max": valid_price}
    )

    assert results == []


# =====================================
# Summarizer tests
# =====================================

def test_structured_summarizer():

    summarizer = ListingSummarizer()

    entities = {
        "bedrooms": 3,
        "bathrooms": 2,
        "location": "Test City",
        "price": 450000,
        "features": ["garage", "backyard"]
    }

    result = summarizer.summarize(
        "Beautiful home with a garage and backyard.",
        entities
    )

    assert "3 beds" in result

    assert "2 baths" in result

    assert "$450,000" in result

    assert "garage" in result


def test_extractive_summarizer():

    summarizer = ListingSummarizer()

    result = summarizer.extractive_summary(
        remarks=(
            "The home was recently renovated. "
            "It features a garage. "
            "The backyard is spacious."
        ),
        entities={"features": ["garage"]},
        num_sentences=1
    )

    assert result == "It features a garage."


def test_summarize_endpoint(client, monkeypatch):

    monkeypatch.setattr(
        main.services,
        "extract_entities",
        lambda text: {
            "bedrooms": 3,
            "bathrooms": 2,
            "features": ["garage"]
        }
    )

    response = client.post(
        "/summarize",
        json={
            "text": "Home with 3 bedrooms and a garage.",
            "summary_type": "structured"
        }
    )

    assert response.status_code == 200

    assert "3 beds" in response.json()["summary"]


# =====================================
# Pydantic validation tests
# =====================================

def test_invalid_top_k(client):

    response = client.post(
        "/search",
        json={
            "query": "house",
            "top_k": -1
        }
    )

    assert response.status_code == 422


def test_empty_query(client):

    response = client.post(
        "/parse-query",
        json={"query": ""}
    )

    assert response.status_code == 422


def test_invalid_summary_type(client):

    response = client.post(
        "/summarize",
        json={
            "text": "Beautiful property.",
            "summary_type": "invalid"
        }
    )

    assert response.status_code == 422


# =====================================
# Caching tests
# =====================================

def test_cache(client, valid_price):

    payload = {
        "query": f"House under ${valid_price}"
    }

    first = client.post(
        "/parse-query",
        json=payload
    )

    second = client.post(
        "/parse-query",
        json=payload
    )

    assert first.status_code == 200

    assert second.status_code == 200

    assert first.json() == second.json()

    stats = client.get("/stats").json()["cache"]

    assert stats["cache_hits"] == 1

    assert stats["cache_misses"] == 1


# =====================================
# Rate limiting tests
# =====================================

def test_rate_limit():

    limiter = RateLimiter(
        limit=10,
        window=1.0
    )

    for _ in range(10):

        assert limiter.allow("127.0.0.1")

    assert not limiter.allow("127.0.0.1")

    assert limiter.allow("127.0.0.2")


def test_rate_limit_response(client, monkeypatch):

    monkeypatch.setattr(
        main.rate_limiter,
        "allow",
        lambda ip: False
    )

    response = client.get("/health")

    assert response.status_code == 429


# =====================================
# Remaining API contract tests
# =====================================

def test_search_endpoint(client, monkeypatch):

    monkeypatch.setattr(
        main.services,
        "search",
        lambda query, top_k: [
            {"id": 1, "price": 450000}
        ]
    )

    response = client.post(
        "/search",
        json={"query": "house", "top_k": 5}
    )

    assert response.status_code == 200

    assert response.json()["count"] == 1


def test_extract_entities(client, monkeypatch):

    monkeypatch.setattr(
        main.services,
        "extract_entities",
        lambda text: {"bedrooms": 3}
    )

    response = client.post(
        "/extract-entities",
        json={"text": "Home with 3 bedrooms."}
    )

    assert response.status_code == 200

    assert response.json()["entities"]["bedrooms"] == 3


def test_compliance(client, monkeypatch):

    monkeypatch.setattr(
        main.services,
        "check_compliance",
        lambda text: {"compliant": False}
    )

    response = client.post(
        "/check-compliance",
        json={"text": "No children allowed."}
    )

    assert response.status_code == 200

    assert not response.json()["compliance"]["compliant"]


def test_batch_compliance(client, monkeypatch):

    monkeypatch.setattr(
        main.services,
        "check_compliance",
        lambda text: {"compliant": True}
    )

    response = client.post(
        "/batch-compliance",
        json={
            "listings": [
                {"text": "Large backyard."},
                {"text": "Renovated kitchen."}
            ]
        }
    )

    assert response.status_code == 200

    assert response.json()["count"] == 2