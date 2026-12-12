ALTER TABLE katalog.cards
    ADD COLUMN research_depth text NOT NULL DEFAULT 'standard'
    CHECK (research_depth IN ('standard', 'scholarly'));
