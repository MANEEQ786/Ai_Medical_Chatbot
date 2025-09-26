# Use a lightweight Python 3.11 image
FROM python:3.11-slim

# Install necessary build dependencies and tools to build Python packages
RUN apt-get update && apt-get install -y \
    gcc \
    libffi-dev \
    build-essential \
    unixodbc unixodbc-dev \
    libssl-dev \
    libxml2-dev \
    libxslt1-dev \
    zlib1g-dev \
    --no-install-recommends && \
    rm -rf /var/lib/apt/lists/* && \
    pip install --upgrade pip setuptools wheel

# Set the working directory inside the container
WORKDIR /code

# Copy only requirements first (better for caching)
COPY ./requirements.txt /code/requirements.txt

# Install dependencies without cache to reduce image size
RUN pip install --no-cache-dir --upgrade -r /code/requirements.txt

# Install gunicorn explicitly (if it's not already in requirements.txt)
RUN pip install gunicorn

# Copy the rest of the application code
COPY . /code/

# Run Gunicorn with Uvicorn workers (or use gunicorn as required)
CMD ["gunicorn", "wsgi:app", "-c", "gunicorn.conf"]
# Or, if you're using uvicorn workers with gunicorn, you can use:
# CMD ["gunicorn", "-k", "uvicorn.workers.UvicornWorker", "-b", "0.0.0.0:4029", "app:app"]