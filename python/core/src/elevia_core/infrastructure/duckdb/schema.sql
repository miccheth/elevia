CREATE TABLE IF NOT EXISTS schema_meta (
    id INTEGER PRIMARY KEY,
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS objects (
    id UUID PRIMARY KEY,
    name VARCHAR NOT NULL,
    kind VARCHAR NOT NULL,
    path VARCHAR,
    is_available BOOLEAN
);

CREATE TABLE IF NOT EXISTS tags (
    id UUID PRIMARY KEY,
    name VARCHAR NOT NULL,
    is_system BOOLEAN NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS tags_name_unique
    ON tags (lower(name));

CREATE TABLE IF NOT EXISTS branches (
    id UUID PRIMARY KEY,
    tag_id UUID NOT NULL,
    parent_id UUID
);

CREATE INDEX IF NOT EXISTS branches_parent_idx ON branches (parent_id);
CREATE INDEX IF NOT EXISTS branches_tag_idx ON branches (tag_id);

CREATE UNIQUE INDEX IF NOT EXISTS branches_parent_tag_unique
    ON branches (
        coalesce(parent_id, '00000000-0000-0000-0000-000000000000'::UUID),
        tag_id
    );

CREATE TABLE IF NOT EXISTS taggings (
    object_id UUID NOT NULL,
    branch_id UUID NOT NULL,
    PRIMARY KEY (object_id, branch_id)
);

CREATE INDEX IF NOT EXISTS taggings_branch_idx ON taggings (branch_id);

CREATE TABLE IF NOT EXISTS namespaces (
    id UUID PRIMARY KEY,
    name VARCHAR NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS namespaces_name_unique
    ON namespaces (lower(name));

CREATE TABLE IF NOT EXISTS object_namespaces (
    object_id UUID NOT NULL,
    namespace_id UUID NOT NULL,
    PRIMARY KEY (object_id, namespace_id)
);

CREATE TABLE IF NOT EXISTS attribute_definitions (
    id UUID PRIMARY KEY,
    key VARCHAR NOT NULL,
    value_type VARCHAR NOT NULL,
    namespace_id UUID,
    element_type VARCHAR,
    enum_value_type VARCHAR,
    allowed_values JSON NOT NULL
);

CREATE INDEX IF NOT EXISTS definitions_namespace_idx
    ON attribute_definitions (namespace_id);

CREATE UNIQUE INDEX IF NOT EXISTS definitions_key_unique
    ON attribute_definitions (
        coalesce(namespace_id, '00000000-0000-0000-0000-000000000000'::UUID),
        lower(key)
    );

CREATE TABLE IF NOT EXISTS object_attributes (
    object_id UUID NOT NULL,
    definition_id UUID NOT NULL,
    value_json JSON NOT NULL,
    PRIMARY KEY (object_id, definition_id)
);

CREATE INDEX IF NOT EXISTS object_attributes_definition_idx
    ON object_attributes (definition_id);
