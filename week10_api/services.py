import math
import re

from pathlib import Path
from functools import cached_property
from collections.abc import Mapping


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class QueryValidationError(ValueError):

    def __init__(self, errors):
        self.errors = errors
        super().__init__("; ".join(errors))


class NLPServices:

    # =====================================
    # Initialize existing NLP components
    # =====================================

    @cached_property
    def schema_validator(self):

        from scripts.schema_validator import SchemaValidator

        return SchemaValidator(
            schema_path=PROJECT_ROOT / "data" / "schema.json"
        )

    @cached_property
    def query_parser(self):

        from scripts.query_parser import QueryParser

        return QueryParser(
            cities=list(
                self.schema_validator.valid_cities.values()
            )
        )

    @cached_property
    def summarizer(self):

        from scripts.listing_summarizer import ListingSummarizer

        return ListingSummarizer()

    @cached_property
    def entity_extractor(self):

        from scripts.entity_extractor import EntityExtractor

        return EntityExtractor()

    @cached_property
    def semantic_searcher(self):

        from scripts.semantic_search import SemanticSearcher

        return SemanticSearcher()

    @cached_property
    def compliance_checker(self):

        from scripts.compliance_checker import ComplianceChecker

        return ComplianceChecker()

    # =====================================
    # Query validation
    # =====================================

    def validate_filters(self, filters):

        valid, errors = self.schema_validator.validate_query(
            filters
        )

        return {
            "valid": valid,
            "errors": errors
        }

    def normalize_filters(self, filters):

        filters = dict(filters)

        if isinstance(filters.get("city"), str):

            city = filters["city"].strip().casefold()

            filters["city"] = (
                self.schema_validator.valid_cities.get(
                    city,
                    filters["city"]
                )
            )

        return filters

    # =====================================
    # Query parsing
    # =====================================

    def parse_query(self, query):

        filters = self.query_parser.parse(query)

        filters = self.normalize_filters(filters)

        validation = self.validate_filters(filters)

        if not validation["valid"]:

            raise QueryValidationError(
                validation["errors"]
            )

        return filters

    def validate_query(self, query):

        filters = self.query_parser.parse(query)

        filters = self.normalize_filters(filters)

        validation = self.validate_filters(filters)

        return {
            "query": query,
            "filters": filters,
            "valid": validation["valid"],
            "errors": validation["errors"]
        }

    # =====================================
    # Safe SQL generation
    # =====================================

    def compile_sql(self, query):

        filters = self.parse_query(query)

        sql, params = self.query_parser.to_sql(
            filters,
            validator=self.schema_validator
        )

        return {
            "query": query,
            "filters": filters,
            "sql": sql,
            "parameters": list(params)
        }

    # =====================================
    # Entity extraction
    # =====================================

    def extract_entities(self, text):

        return self.entity_extractor.extract(text)

    # =====================================
    # Summarization
    # =====================================

    def summarize(
        self,
        text,
        max_sentences=2,
        summary_type="structured"
    ):

        entities = self.extract_entities(text)

        if not isinstance(entities, Mapping):

            raise ValueError(
                "Entity extractor must return a dictionary."
            )

        if summary_type == "extractive":

            return self.summarizer.extractive_summary(
                remarks=text,
                entities=entities,
                num_sentences=max_sentences
            )

        return self.summarizer.summarize(
            remarks=text,
            entities=entities
        )

    # =====================================
    # Fair Housing compliance
    # =====================================

    def check_compliance(self, text):

        return self.compliance_checker.check_listing(text)

    # =====================================
    # Semantic search
    # =====================================

    def search(self, query, top_k=10):

        # Parse and validate before running semantic search.
        filters = self.parse_query(query)

        candidates = self.semantic_searcher.search(
            query,
            min(top_k * 5, 500)
        )

        # Convert DataFrame results into listing dictionaries.
        if hasattr(candidates, "to_dict"):

            candidates = candidates.to_dict(
                orient="records"
            )

        results = self.apply_filters(
            candidates,
            filters
        )

        return results[:top_k]

    # =====================================
    # Structured filtering
    # =====================================

    def apply_filters(self, results, filters):

        filters = self.normalize_filters(filters)

        validation = self.validate_filters(filters)

        if not validation["valid"]:

            raise QueryValidationError(
                validation["errors"]
            )

        if not filters:

            return list(results)

        filtered_results = []

        for listing in results:

            if not isinstance(listing, Mapping):

                raise ValueError(
                    "Search results must contain dictionaries."
                )

            if self.matches_filters(listing, filters):

                filtered_results.append(listing)

        return filtered_results

    @staticmethod
    def get_value(listing, *columns):

        for column in columns:

            if column not in listing:
                continue

            value = listing[column]

            if value is None:
                continue

            if str(value).strip().casefold() in (
                "", "nan", "none", "<na>", "nat"
            ):
                continue

            return value

        return None

    @staticmethod
    def to_number(value):

        if value is None or isinstance(value, bool):

            return None

        try:

            number = float(
                str(value)
                .replace("$", "")
                .replace(",", "")
                .strip()
            )

            return number if math.isfinite(number) else None

        except (TypeError, ValueError):

            return None

    def matches_filters(self, listing, filters):

        columns = self.query_parser.columns

        price = self.to_number(
            self.get_value(
                listing,
                "price",
                columns["price"]
            )
        )

        bedrooms = self.to_number(
            self.get_value(
                listing,
                "bedrooms",
                columns["bedrooms"]
            )
        )

        bathrooms = self.to_number(
            self.get_value(
                listing,
                "bathrooms",
                columns["bathrooms"]
            )
        )

        city = self.get_value(
            listing,
            "city",
            columns["city"]
        )

        remarks = self.get_value(
            listing,
            "remarks",
            "description",
            columns["remarks"]
        )

        # -----------------------------
        # Price filters
        # -----------------------------

        if "price_min" in filters:

            if price is None or price < filters["price_min"]:

                return False

        if "price_max" in filters:

            if price is None or price > filters["price_max"]:

                return False

        # -----------------------------
        # Bedroom and bathroom filters
        # -----------------------------

        for field, value in (
            ("bedrooms", bedrooms),
            ("bathrooms", bathrooms)
        ):

            if field in filters:

                if value is None or value != filters[field]:

                    return False

            minimum = field + "_min"
            maximum = field + "_max"

            if minimum in filters:

                if value is None or value < filters[minimum]:

                    return False

            if maximum in filters:

                if value is None or value > filters[maximum]:

                    return False

        # -----------------------------
        # City filter
        # -----------------------------

        if "city" in filters:

            if city is None:

                return False

            if str(city).strip().casefold() != (
                filters["city"].strip().casefold()
            ):

                return False

        # -----------------------------
        # Required and excluded amenities
        # -----------------------------

        for filter_key, required in (
            ("amenities", True),
            ("exclude_amenities", False)
        ):

            for amenity in filters.get(filter_key, []):

                if remarks is None:

                    return False

                patterns = self.query_parser.AMENITIES[
                    amenity
                ]

                pattern = (
                    r"(?<!\w)(?:"
                    + "|".join(patterns)
                    + r")(?!\w)"
                )

                found = bool(
                    re.search(
                        pattern,
                        str(remarks),
                        re.IGNORECASE
                    )
                )

                if found != required:

                    return False

        return True