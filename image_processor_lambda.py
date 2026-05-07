import json
import os
import boto3
from urllib.parse import unquote_plus
from PIL import Image
import io
import uuid
import datetime

s3 = boto3.client('s3')
dynamodb = boto3.resource('dynamodb')

ORIGINAL_BUCKET_NAME = os.environ.get('ORIGINAL_BUCKET_NAME')
THUMBNAIL_BUCKET_NAME = os.environ.get('THUMBNAIL_BUCKET_NAME')
DYNAMODB_IMAGES_TABLE_NAME = os.environ.get('DYNAMODB_IMAGES_TABLE_NAME')

def lambda_handler(event, context):
    print(f"Received event: {json.dumps(event)}")

    if not event['Records']:
        print("No records in the event.")
        return {'statusCode': 200, 'body': 'No S3 records to process'}

    table = dynamodb.Table(DYNAMODB_IMAGES_TABLE_NAME)

    for record in event['Records']:
        bucket_name = record['s3']['bucket']['name']
        key = unquote_plus(record['s3']['object']['key'])
        file_size = record['s3']['object']['size']

        print(f"Processing image: {key} from bucket: {bucket_name}")

        try:
            response = s3.get_object(Bucket=bucket_name, Key=key)
            image_content = response['Body'].read()
            
            # Extract user_id from S3 object metadata
            user_id = response['Metadata'].get('user_id')
            if not user_id:
                print(f"Warning: user_id not found in metadata for {key}. Skipping thumbnail generation and metadata storage.")
                continue # Skip if user_id is missing, as it's now a required field

            img = Image.open(io.BytesIO(image_content))
            width, height = img.size
            mime_type = img.format 

            thumbnail_key = f"thumbnails/{user_id}/{os.path.basename(key)}" # Organize thumbnails by user_id
            thumbnail_size = (128, 128)
            img.thumbnail(thumbnail_size)

            thumbnail_buffer = io.BytesIO()
            save_format = mime_type if mime_type in ['JPEG', 'PNG', 'GIF'] else 'JPEG'
            if save_format == 'JPEG':
                img.save(thumbnail_buffer, format=save_format, quality=85)
            else:
                img.save(thumbnail_buffer, format=save_format)
            thumbnail_buffer.seek(0)
            
            s3.put_object(
                Bucket=THUMBNAIL_BUCKET_NAME,
                Key=thumbnail_key,
                Body=thumbnail_buffer,
                ContentType=f"image/{save_format.lower()}"
            )
            print(f"Uploaded thumbnail: {thumbnail_key} to {THUMBNAIL_BUCKET_NAME}")

            image_id = str(uuid.uuid4())
            table.put_item(
                Item={
                    'image_id': image_id,
                    'user_id': user_id, # Store user ID with the image metadata
                    'original_image_key': key,
                    'thumbnail_image_key': thumbnail_key,
                    'upload_timestamp': record['eventTime'],
                    'file_size': file_size,
                    'dimensions': f"{width}x{height}",
                    'mime_type': f"image/{mime_type.lower()}"
                }
            )
            print(f"Stored metadata for image_id: {image_id} (user: {user_id}) in DynamoDB.")

        except Exception as e:
            print(f"Error processing image {key}: {e}")
            raise e

    return {'statusCode': 200, 'body': 'Images processed successfully'}
