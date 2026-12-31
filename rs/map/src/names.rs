//! What is known by its name: folders that are no part of a program, libraries and stores.

/// A folder of any of these names has no piece.
const ASIDE: [&str; 24] = [
    "test",
    "tests",
    "__tests__",
    "testdata",
    "test-data",
    "fixture",
    "fixtures",
    "__fixtures__",
    "mocks",
    "__mocks__",
    "e2e",
    "fuzz",
    "example",
    "examples",
    "demo",
    "demos",
    "sample",
    "samples",
    "vendor",
    "vendored",
    "third_party",
    "third-party",
    "node_modules",
    "target",
];
/// Nor a compose file in these ones, or with one of these words in its name.
const TRIALS: [&str; 10] = ["scripts", "qa", "ci", "perf", "bench", "test", "tests", "e2e", "check", "diag"];

/// A folder of the root that a package without a folder does not count as its own.
pub(crate) const NOT_CODE: [&str; 5] = ["docs", "specs", "progress", "steering", "node_modules"];

/// Where a package of the root usually has its page.
pub(crate) const FRONTS: [&str; 6] = ["frontend", "front", "web", "webapp", "client", "ui"];

pub(crate) const FRAMES: [(&str, &str); 7] = [
    ("next", "Next.js"),
    ("@angular/core", "Angular"),
    ("svelte", "Svelte"),
    ("@sveltejs/kit", "Svelte"),
    ("vue", "Vue"),
    ("nuxt", "Vue"),
    ("react", "React"),
];

/// Libraries that answer to HTTP. One of Go also counts with what follows it.
const SERVERS: [&str; 35] = [
    "axum",
    "actix-web",
    "warp",
    "rocket",
    "poem",
    "salvo",
    "tide",
    "tiny_http",
    "rouille",
    "fastapi",
    "flask",
    "django",
    "starlette",
    "aiohttp",
    "tornado",
    "sanic",
    "falcon",
    "bottle",
    "litestar",
    "quart",
    "uvicorn",
    "gunicorn",
    "express",
    "fastify",
    "koa",
    "hono",
    "@nestjs/core",
    "@hapi/hapi",
    "github.com/gin-gonic/gin",
    "github.com/labstack/echo",
    "github.com/gofiber/fiber",
    "github.com/go-chi/chi",
    "github.com/gorilla/mux",
    "github.com/julienschmidt/httprouter",
    "connectrpc.com/connect",
];

pub(crate) struct Store {
    pub(crate) tech: &'static str,
    images: &'static str,
    clients: &'static str,
}

const fn of(tech: &'static str, images: &'static str, clients: &'static str) -> Store {
    Store { tech, images, clients }
}

/// Each one with the words of its images and its libraries.
const STORES: [Store; 11] = [
    of(
        "PostgreSQL",
        "postgres postgresql postgis timescaledb pgvector",
        "postgres tokio-postgres deadpool-postgres psycopg psycopg2 psycopg2-binary asyncpg pg pg-promise github.com/lib/pq \
         github.com/jackc/pgx",
    ),
    of(
        "MySQL",
        "mysql mariadb percona",
        "mysql mysql2 mysql_async pymysql mysqlclient aiomysql mariadb github.com/go-sql-driver/mysql",
    ),
    of("MongoDB", "mongo mongodb", "mongodb mongoose pymongo motor mongoengine go.mongodb.org/mongo-driver"),
    of(
        "Redis",
        "redis valkey keydb dragonfly",
        "redis fred deadpool-redis rq celery arq ioredis bullmq @redis/client github.com/redis/go-redis github.com/go-redis/redis",
    ),
    of("NATS", "nats", "async-nats nats nats-py @nats-io/transport-node github.com/nats-io/nats.go"),
    of(
        "S3",
        "minio seaweedfs garage",
        "aws-sdk-s3 object_store rust-s3 minio boto3 aioboto3 @aws-sdk/client-s3 github.com/minio/minio-go \
         github.com/aws/aws-sdk-go-v2/service/s3",
    ),
    of("RabbitMQ", "rabbitmq", "lapin pika aio-pika celery kombu amqplib github.com/rabbitmq/amqp091-go"),
    of(
        "Kafka",
        "kafka redpanda",
        "rdkafka kafka-python confluent-kafka aiokafka kafkajs github.com/segmentio/kafka-go github.com/IBM/sarama",
    ),
    of("Elasticsearch", "elasticsearch", "elasticsearch @elastic/elasticsearch github.com/elastic/go-elasticsearch"),
    of("OpenSearch", "opensearch", "opensearch opensearch-py @opensearch-project/opensearch"),
    of(
        "ClickHouse",
        "clickhouse",
        "clickhouse clickhouse-connect clickhouse-driver @clickhouse/client github.com/ClickHouse/clickhouse-go",
    ),
];

/// They speak with any store of SQL.
const SQL: [&str; 16] = [
    "sqlx",
    "diesel",
    "diesel-async",
    "sea-orm",
    "sqlalchemy",
    "sqlmodel",
    "tortoise-orm",
    "peewee",
    "django",
    "@prisma/client",
    "typeorm",
    "drizzle-orm",
    "knex",
    "sequelize",
    "gorm.io/gorm",
    "github.com/jmoiron/sqlx",
];
/// What looks at a store, or watches it, is none.
const AROUND: [&str; 12] = [
    "exporter",
    "ui",
    "express",
    "commander",
    "insight",
    "admin",
    "backup",
    "proxy",
    "operator",
    "console",
    "dashboards",
    "connect",
];

pub(crate) fn aside(file: &str) -> bool {
    let folders = file.rsplit_once('/').map_or("", |(folders, _)| folders);
    folders.split('/').any(|one| one.starts_with('.') || ASIDE.contains(&one))
}

pub(crate) fn trial(file: &str) -> bool {
    file.split(['/', '.']).any(|one| TRIALS.contains(&one))
}

/// A library, or a package of the module of Go that it is.
fn is(library: &str, client: &str) -> bool {
    library.strip_prefix(client).is_some_and(|rest| rest.is_empty() || client.contains('.') && rest.starts_with('/'))
}

pub(crate) fn serves(library: &str) -> bool {
    SERVERS.iter().any(|one| is(library, one))
}

/// The store that an image is.
pub(crate) fn store(image: &str) -> Option<&'static Store> {
    let name = image.split('@').next()?.rsplit('/').next()?.split(':').next()?;
    let words = || name.split(['-', '_']);
    if words().any(|word| AROUND.contains(&word)) {
        return None;
    }
    STORES.iter().find(|store| words().any(|word| store.images.split(' ').any(|one| one == word)))
}

/// Whether a library speaks with the stores of a kind.
pub(crate) fn speaks(library: &str, tech: &str) -> bool {
    let mut stores = STORES.iter().filter(|store| store.tech == tech);
    let sql = matches!(tech, "PostgreSQL" | "MySQL") && SQL.iter().any(|one| is(library, one));
    sql || stores.any(|store| store.clients.split_whitespace().any(|one| is(library, one)))
}
