// MongoDB initialization script
// Creates application user with read/write permissions

db = db.getSiblingDB("tarim_web");

db.createUser({
  user: "tarimapp",
  pwd: "changeme",
  roles: [
    { role: "readWrite", db: "tarim_web" }
  ]
});

// Create collections with validation
db.createCollection("users", {
  validator: {
    $jsonSchema: {
      bsonType: "object",
      required: ["email", "password_hash", "created_at"],
      properties: {
        email: {
          bsonType: "string",
          description: "must be a string and is required"
        },
        password_hash: {
          bsonType: "string",
          description: "must be a string and is required"
        },
        created_at: {
          bsonType: "date",
          description: "must be a date and is required"
        }
      }
    }
  }
});

print("MongoDB initialization completed");
