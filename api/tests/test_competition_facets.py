from app.main import competitions


class CompetitionFacetConnection:
    def __init__(self):
        self.query = None

    def execute(self, query):
        self.query = query
        return self

    def fetchall(self):
        return [
            {"competition": "Premier League", "country": "England",
             "seasons": ["2024-25", "2025-26", "2023-24"]},
            {"competition": "Premier League", "country": "Kenya", "seasons": None},
        ]


def test_competition_facets_include_sorted_distinct_seasons():
    conn = CompetitionFacetConnection()

    result = competitions(conn=conn)

    assert "ARRAY_AGG(DISTINCT" in conn.query
    assert "GROUP BY 1, 2" in conn.query
    assert result["items"] == [
        {"competition": "Premier League", "country": "England",
         "seasons": ["2023-24", "2024-25", "2025-26"]},
        {"competition": "Premier League", "country": "Kenya", "seasons": []},
    ]
