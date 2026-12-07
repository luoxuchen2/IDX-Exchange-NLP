import logging
import time

from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse
from fastapi.encoders import jsonable_encoder

from .schemas import (
    SearchRequest,
    SearchResponse,
    QueryRequest,
    TextRequest,
    SummaryRequest,
    ComplianceRequest,
    BatchComplianceRequest
)

from .cache import ResponseCache
from .rate_limiter import RateLimiter
from .services import NLPServices, QueryValidationError


# =====================================
# Logging
# =====================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s"
)

logger = logging.getLogger("real_estate_api")


# =====================================
# Application setup
# =====================================

app = FastAPI(
    title="IDX Exchange Real Estate NLP API",
    description=(
        "Semantic search, query parsing, schema validation, "
        "entity extraction, listing summarization, "
        "and Fair Housing compliance."
    ),
    version="1.0.0"
)

cache = ResponseCache(maxsize=1000, ttl=300)

rate_limiter = RateLimiter(
    limit=10,
    window=1.0
)

services = NLPServices()

START_TIME = time.monotonic()


# =====================================
# Middleware
# =====================================

@app.middleware("http")
async def request_middleware(request: Request, call_next):

    start = time.perf_counter()

    ip_address = (
        request.client.host
        if request.client
        else "unknown"
    )

    if not rate_limiter.allow(ip_address):

        logger.warning("Rate limit exceeded: %s", ip_address)

        return JSONResponse(
            status_code=429,
            content={
                "detail": "Maximum 10 requests per second."
            },
            headers={"Retry-After": "1"}
        )

    try:

        response = await call_next(request)

    except Exception:

        logger.exception("Unhandled API error")

        response = JSONResponse(
            status_code=500,
            content={
                "detail": "Internal server error."
            }
        )

    duration = time.perf_counter() - start

    response.headers["X-Process-Time"] = str(
        round(duration, 6)
    )

    logger.info(
        "%s %s | Status: %s | Duration: %.4fs",
        request.method,
        request.url.path,
        response.status_code,
        duration
    )

    return response


# =====================================
# Caching and exception handling
# =====================================

def cached_call(endpoint, payload, operation):

    key = cache.make_key(endpoint, payload)

    cached_result = cache.get(key)

    if cached_result is not None:

        logger.info("Cache hit: %s", endpoint)

        return cached_result

    logger.info("Cache miss: %s", endpoint)

    try:

        result = jsonable_encoder(operation())

    except QueryValidationError as error:

        raise HTTPException(
            status_code=422,
            detail={
                "message": "Invalid listing query.",
                "errors": error.errors
            }
        )

    except HTTPException:

        raise

    except (
        ImportError,
        FileNotFoundError,
        NotImplementedError,
        LookupError
    ):

        logger.exception("NLP service unavailable")

        raise HTTPException(
            status_code=503,
            detail="NLP service is not configured."
        )

    except Exception:

        logger.exception("NLP operation failed")

        raise HTTPException(
            status_code=500,
            detail="NLP operation failed."
        )

    cache.set(key, result)

    return result


# =====================================
# Endpoint 1: API information
# =====================================

@app.get("/", tags=["System"])
def root():

    return {
        "name": "IDX Exchange NLP API",
        "version": "1.0.0",
        "documentation": "/docs"
    }


# =====================================
# Endpoint 2: Health check
# =====================================

@app.get("/health", tags=["System"])
def health():

    return {
        "status": "running",
        "uptime_seconds": round(
            time.monotonic() - START_TIME, 2
        )
    }


# =====================================
# Endpoint 3: Semantic search
# =====================================

@app.post(
    "/search",
    response_model=SearchResponse,
    tags=["Search"]
)
def search_listings(request: SearchRequest):

    def operation():

        results = services.search(
            request.query,
            request.top_k
        )

        return {
            "query": request.query,
            "results": results,
            "count": len(results)
        }

    return cached_call(
        "search",
        request.model_dump(),
        operation
    )


# =====================================
# Endpoint 4: Query parsing
# =====================================

@app.post("/parse-query", tags=["Search"])
def parse_query(request: QueryRequest):

    return cached_call(
        "parse-query",
        request.model_dump(),
        lambda: {
            "query": request.query,
            "filters": services.parse_query(
                request.query
            )
        }
    )


# =====================================
# Endpoint 5: Query validation
# =====================================

@app.post("/validate-query", tags=["Search"])
def validate_query(request: QueryRequest):

    return cached_call(
        "validate-query",
        request.model_dump(),
        lambda: services.validate_query(
            request.query
        )
    )


# =====================================
# Endpoint 6: Safe SQL compilation
# =====================================

@app.post("/compile-sql", tags=["Search"])
def compile_sql(request: QueryRequest):

    return cached_call(
        "compile-sql",
        request.model_dump(),
        lambda: services.compile_sql(
            request.query
        )
    )


# =====================================
# Endpoint 7: Entity extraction
# =====================================

@app.post("/extract-entities", tags=["NLP"])
def extract_entities(request: TextRequest):

    return cached_call(
        "extract-entities",
        request.model_dump(),
        lambda: {
            "entities": services.extract_entities(
                request.text
            )
        }
    )


# =====================================
# Endpoint 8: Summarization
# =====================================

@app.post("/summarize", tags=["NLP"])
def summarize(request: SummaryRequest):

    return cached_call(
        "summarize",
        request.model_dump(),
        lambda: {
            "summary_type": request.summary_type,
            "summary": services.summarize(
                text=request.text,
                max_sentences=request.max_sentences,
                summary_type=request.summary_type
            )
        }
    )


# =====================================
# Endpoint 9: Compliance checking
# =====================================

@app.post(
    "/check-compliance",
    tags=["Fair Housing"]
)
def check_compliance(request: ComplianceRequest):

    return cached_call(
        "check-compliance",
        request.model_dump(),
        lambda: {
            "compliance": services.check_compliance(
                request.text
            )
        }
    )


# =====================================
# Endpoint 10: API statistics
# =====================================

@app.get("/stats", tags=["System"])
def statistics():

    return {
        "uptime_seconds": round(
            time.monotonic() - START_TIME, 2
        ),
        "rate_limit": "10 requests/second/IP",
        "cache": cache.stats()
    }


# =====================================
# Endpoint 11: Batch compliance
# =====================================

@app.post(
    "/batch-compliance",
    tags=["Fair Housing"]
)
def batch_compliance(request: BatchComplianceRequest):

    return cached_call(
        "batch-compliance",
        request.model_dump(),
        lambda: {
            "count": len(request.listings),
            "results": [
                services.check_compliance(listing.text)
                for listing in request.listings
            ]
        }
    )