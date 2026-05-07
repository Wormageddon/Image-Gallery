import json
import os
import boto3
from urllib.parse import unquote_plus
from flask import Flask, request, jsonify, session, redirect, url_for, send_from_directory, send_file
from flask_cors import CORS
from flask_login import LoginManager, login_user, logout_user, login_required, current_user, UserMixin
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
import uuid
import datetime
import io
from botocore.exceptions import ClientError

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('FLASK_SECRET_KEY', 'a-very-secret-key-that-should-be-in-env-vars') # Use an environment variable in production!
CORS(app, supports_credentials=True) # Enable CORS with credentials for sessions

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

ph = PasswordHasher()

# AWS S3 and DynamoDB clients
s3_client = boto3.client('s3', region_name='us-east-1')
dynamodb = boto3.resource('dynamodb', region_name='us-east-1')

# Get bucket and table names from environment variables
ORIGINAL_BUCKET_NAME = os.environ.get('ORIGINAL_BUCKET_NAME', 'openclaw-image-app-7d72c4ed-original-images')
THUMBNAIL_BUCKET_NAME = os.environ.get('THUMBNAIL_BUCKET_NAME', 'openclaw-image-app-7d72c4ed-thumbnails')
DYNAMODB_IMAGES_TABLE_NAME = os.environ.get('DYNAMODB_IMAGES_TABLE_NAME', 'openclaw-image-app-metadata')
DYNAMODB_USERS_TABLE_NAME = os.environ.get('DYNAMODB_USERS_TABLE_NAME', 'openclaw-image-app-users')

images_table = dynamodb.Table(DYNAMODB_IMAGES_TABLE_NAME)
users_table = dynamodb.Table(DYNAMODB_USERS_TABLE_NAME)

# User class for Flask-Login
class User(UserMixin):
    def __init__(self, username, user_id):
        self.username = username
        self.user_id = user_id

    def get_id(self):
        return self.user_id

@login_manager.user_loader
def load_user(user_id):
    response = users_table.get_item(Key={'user_id': user_id})
    user_data = response.get('Item')
    if user_data:
        return User(username=user_data['username'], user_id=user_data['user_id'])
    return None

# Note: user_loader by default expects get_id() to return a string. DynamoDB stores it as string, so this is fine.
# However, DynamoDB primary keys are typically `username` not `user_id`. Let's adjust load_user to retrieve by user_id first
# and register / login to store unique user_id as primary key and username as a GSI if needed for lookup.
# For now, let's make username the primary key of the User table for simplicity in load_user.
# Reverting primary key of user table to 'user_id' and using a GSI or scan for username lookup if needed.
# For simplicity, current load_user assumes user_id is the primary key. Let's create an index if we want to load by username
# For initial implementation, we'll perform a scan for username during `load_user` and `login` (not efficient for large app)
# If username is passed to load_user, it's expected to be user_id.


def get_current_user_id():
    if current_user.is_authenticated:
        return current_user.user_id
    return 'anonymous_uploads'

@app.route('/register', methods=['POST'])
def register():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400

    # Check if username already exists (perform a scan, not efficient for production)
    response = users_table.scan(FilterExpression=boto3.dynamodb.conditions.Attr('username').eq(username))
    if response['Items']:
        return jsonify({'error': 'Username already exists'}), 409

    hashed_password = ph.hash(password)
    new_user_id = str(uuid.uuid4())
    
    try:
        users_table.put_item(
            Item={
                'username': username,
                'user_id': new_user_id, # Making user_id the primary key
                'password_hash': hashed_password,
                'created_at': datetime.datetime.utcnow().isoformat()
            }
        )
        user = User(username=username, user_id=new_user_id)
        login_user(user)
        return jsonify({'message': 'Registration successful', 'user': {'username': username, 'user_id': new_user_id}}), 201
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')

    if not username or not password:
        return jsonify({'error': 'Username and password are required'}), 400

    # Retrieve user by username (perform a scan, not efficient for production)
    response = users_table.scan(FilterExpression=boto3.dynamodb.conditions.Attr('username').eq(username))
    user_data = response['Items'][0] if response['Items'] else None

    if user_data:
        try:
            ph.verify(user_data['password_hash'], password)
            user = User(username=user_data['username'], user_id=user_data['user_id'])
            login_user(user)
            return jsonify({'message': 'Login successful', 'user': {'username': user_data['username'], 'user_id': user_data['user_id']}}), 200
        except VerifyMismatchError:
            return jsonify({'error': 'Invalid username or password'}), 401
        except Exception as e:
            return jsonify({'error': str(e)}), 500
    
    return jsonify({'error': 'Invalid username or password'}), 401

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return jsonify({'message': 'Logged out successfully'}), 200

@app.route('/')
def serve_index():
    return send_from_directory('../', 'index.html')

@app.route('/<path:filename>')
def serve_static(filename):
    return send_from_directory('../', filename)

@app.route('/status')
def status():
    if current_user.is_authenticated:
        return jsonify({'authenticated': True, 'username': current_user.username, 'user_id': current_user.user_id}), 200
    return jsonify({'authenticated': False}), 200


@app.route('/upload', methods=['POST'])
def upload_image():
    if 'images' not in request.files:
        return jsonify({'error': 'No image files provided'}), 400
    
    uploaded_files = request.files.getlist('images')
    upload_results = []

    for file in uploaded_files:
        if file.filename == '':
            upload_results.append({'filename': '(empty)', 'status': 'skipped', 'message': 'No selected file'})
            continue

        if file:
            try:
                file_name = file.filename
                user_id_for_current_op = get_current_user_id()
                # Include user_id in S3 object metadata
                s3_key = f"users/{user_id_for_current_op}/{file_name}" # Organize by user_id
                
                s3_client.upload_fileobj(file, ORIGINAL_BUCKET_NAME, s3_key, ExtraArgs={'Metadata': {'user_id': user_id_for_current_op}})

                # Store metadata in DynamoDB
                images_table.put_item(
                    Item={
                        'image_id': str(uuid.uuid4()), # Unique ID for this image entry
                        'user_id': user_id_for_current_op,
                        'original_image_key': s3_key,
                        'thumbnail_image_key': '', # Placeholder for a future thumbnail, if any
                        'upload_timestamp': datetime.datetime.utcnow().isoformat(),
                        'file_name': file_name
                    }
                )
                upload_results.append({'filename': file_name, 'status': 'success', 'message': 'Uploaded to S3 and metadata saved'})
            except Exception as e:
                upload_results.append({'filename': file_name, 'status': 'failed', 'message': str(e)})

    return jsonify({'message': 'Upload process completed', 'results': upload_results}), 200

@app.route('/images', methods=['GET'])
def list_images():
    try:
        user_id_for_current_op = get_current_user_id()
        # Fetch images only for the current user or anonymous_uploads
        response = images_table.scan(FilterExpression=boto3.dynamodb.conditions.Attr('user_id').eq(user_id_for_current_op))
        items = response.get('Items', [])

        for item in items:
            if 'original_image_key' in item:
                # Generate a URL for the image proxy
                item['thumbnail_url'] = url_for('image_proxy', s3_key=item['original_image_key'])
            else:
                # Fallback if somehow original_image_key is missing
                item['thumbnail_url'] = ''

        items.sort(key=lambda x: x.get('upload_timestamp', ''), reverse=True)

        return jsonify(items), 200
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/image-proxy/<path:s3_key>')
def image_proxy(s3_key):
    try:
        # Ensure access control here if needed, e.g., check if the image belongs to the current user
        # For now, it will serve any image if s3_key is known.

        response = s3_client.get_object(Bucket=ORIGINAL_BUCKET_NAME, Key=s3_key)
        image_data = response['Body'].read()
        content_type = response.get('ContentType', 'application/octet-stream')
        
        return send_file(
            io.BytesIO(image_data),
            mimetype=content_type,
            as_attachment=False,
            download_name=s3_key.split('/')[-1] # Propose a download name
        )
    except s3_client.exceptions.NoSuchKey:
        return jsonify({'error': 'Image not found'}), 404
    except Exception as e:
        return jsonify({'error': f'Error serving image: {str(e)}'}), 500

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
