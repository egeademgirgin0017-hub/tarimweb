from app.database import db_instance
from app import create_app

app = create_app()
app.logger.info = print
db_instance.ensure_indexes(app)
print("Indexes ensured")
