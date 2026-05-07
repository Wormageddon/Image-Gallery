import os
import uuid
import sys
from flask import Flask, request, jsonify, current_app, send_from_directory
from flask_cors import CORS
import boto3
from botocore.exceptions import NoCredentialsError, ClientError

app = Flask(__name__)
CORS(app) # Enable CORS for frontend communication

# AWS S3 and DynamoDB clients
s3_client = boto3.client('s3', region_name='us-east-1')
dynamodb = boto3.resource('dynamodb', region_name='us-east-1')

# Get bucket and table names from environment variables
ORIGINAL_BUCKET_NAME = os.environ.get('ORIGINAL_BUCKET_NAME', 'openclaw-image-app-7d72c4ed-original-images')
THUMBNAIL_BUCKET_NAME = os.environ.get('THUMBNAIL_BUCKET_NAME', 'openclaw-image-app-7d72c4ed-thumbnails')
DYNAMODB_METADATA_TABLE_NAME = os.environ.get('DYNAMODB_METADATA_TABLE_NAME', 'openclaw-image-app-metadata')

metadata_table = dynamodb.Table(DYNAMODB_METADATA_TABLE_NAME)

# --- Image API Routes ---

@app.route('/api/upload', methods=['POST'])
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
                s3_key = f"public-uploads/{str(uuid.uuid4())}_{file_name}"
                
                s3_client.upload_fileobj(file, ORIGINAL_BUCKET_NAME, s3_key)
                upload_results.append({'filename': file_name, 'status': 'success', 'message': 'Uploaded to S3'})
            except NoCredentialsError:
                upload_results.append({'filename': file_name, 'status': 'failed', 'message': 'AWS credentials not available'})
            except Exception as e:
                upload_results.append({'filename': file_name, 'status': 'failed', 'message': str(e)})

    return jsonify({'message': 'Upload process completed', 'results': upload_results}), 200

@app.route('/api/images', methods=['GET'])
def list_images():
    try:
        response = metadata_table.scan()
        items = response.get('Items', [])

        for item in items:
            item['thumbnail_url'] = f"https://{THUMBNAIL_BUCKET_NAME}.s3.amazonaws.com/{item['thumbnail_image_key']}" if 'thumbnail_image_key' in item else f"https://{ORIGINAL_BUCKET_NAME}.s3.amazonaws.com/{item['original_image_key']}"

        items.sort(key=lambda x: x.get('upload_timestamp', ''), reverse=True)
        return jsonify(items), 200
    except ClientError as e:
        print(f"DynamoDB error during image listing: {e.response['Error']['Message']}")
        return jsonify({'error': 'Database error during image listing'}), 500
    except Exception as e:
        print(f"Unexpected error during image listing: {str(e)}")
        return jsonify({'error': str(e)}), 500

@app.before_request
def log_request_info():
    print(f"[Flask Debug] Request Path: {request.path}", file=sys.stderr)
    print(f"[Flask Debug] Script Root: {request.script_root}", file=sys.stderr)
    if request.url_rule:
        print(f"[Flask Debug] URL Rule: {request.url_rule.endpoint} - {request.url_rule.rule}", file=sys.stderr)
    else:
        print(f"[Flask Debug] No URL Rule matched.", file=sys.stderr)
    print(f"[Flask Debug] URL Map Rules: {[str(r) for r in current_app.url_map.iter_rules()]}", file=sys.stderr)


@app.route('/debug-env')
def debug_env():
    from flask import current_app # Import current_app inside the function to avoid circular imports

    rules = []
    for rule in current_app.url_map.iter_rules():
        rules.append({'endpoint': rule.endpoint, 'methods': ','.join(rule.methods), 'rule': str(rule)})

    return jsonify({
        "path": request.path,
        "full_path": request.full_path,
        "args": request.args,
        "base_url": request.base_url,
        "url": request.url,
        "url_root": request.url_root,
        "environ": {k: str(v) for k, v in request.environ.items()},
        "url_map_rules": rules
    })

@app.route('/api/debug-routes', methods=['GET'])
def debug_routes():
    rules = []
    for rule in app.url_map.iter_rules():
        rules.append({'endpoint': rule.endpoint, 'methods': ','.join(rule.methods), 'rule': str(rule)})
    return jsonify(rules), 200

@app.route('/')
def serve_index():
    return send_from_directory('.', 'index.html')

@app.route('/style.css')
def serve_style():
    return send_from_directory('.', 'style.css')

@app.route('/script.js')
def serve_script():
    return send_from_directory('.', 'script.js')

@app.route('/')
def serve_index():
    return send_from_directory('.', 'index.html')

@app.route('/style.css')
def serve_style():
    return send_from_directory('.', 'style.css')

@app.route('/script.js')
def serve_script():
    return send_from_directory('.', 'script.js')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
