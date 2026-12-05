FROM python:3.12
WORKDIR /app
COPY . .
RUN pip install -r requirements.txt
RUN python manage.py collectstatic --noinput
EXPOSE 8080
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "hostal-terra.wsgi"]
