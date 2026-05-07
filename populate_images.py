import os
import requests
import boto3
import time
import uuid

def populate_gallery_with_dummy_images(num_images=5):
    print("Script started!") # Added for debugging
    s3_client = boto3.client('s3', region_name='us-east-1')
    dynamodb = boto3.resource('dynamodb', region_name='us-east-1')

    original_bucket_name = os.environ.get('ORIGINAL_BUCKET_NAME', 'openclaw-image-app-7d72c4ed-original-images')
    thumbnail_bucket_name = os.environ.get('THUMBNAIL_BUCKET_NAME', 'openclaw-image-app-7d72c4ed-thumbnails')
    dynamodb_metadata_table_name = os.environ.get('DYNAMODB_METADATA_TABLE_NAME', 'openclaw-image-app-metadata')

    metadata_table = dynamodb.Table(dynamodb_metadata_table_name)

    print(f"Original Bucket: {original_bucket_name}") # Added for debugging
    print(f"Thumbnail Bucket: {thumbnail_bucket_name}") # Added for debugging
    print(f"Metadata Table: {dynamodb_metadata_table_name}") # Added for debugging
    print(f"Seeding {num_images} public images...")

    for i in range(num_images):
        try:
            # Fetch a random image
            image_width = 800
            image_height = 600
            print(f"Fetching image {i+1} from picsum.photos...") # Added for debugging
            response = requests.get(f"https://picsum.photos/{image_width}/{image_height}?random={uuid.uuid4()}", stream=True)
            response.raise_for_status()

            # Generate a unique filename
            original_filename = f"random_image_{uuid.uuid4().hex[:8]}.jpg"
            original_s3_key = f"public-uploads/{original_filename}"
            thumbnail_s3_key = f"public-thumbnails/{original_filename}" # Placeholder thumbnail key

            # Upload to S3 original bucket
            print(f"Uploading {original_filename} to S3...") # Added for debugging
            s3_client.upload_fileobj(response.raw, original_bucket_name, original_s3_key, 
                                     ExtraArgs={'ContentType': 'image/jpeg'})
            print(f"Uploaded {original_filename} to {original_bucket_name}")

            # Add metadata to DynamoDB
            print(f"Adding metadata for {original_filename} to DynamoDB...") # Added for debugging
            metadata_table.put_item(
                Item={
                    'image_id': str(uuid.uuid4()),
                    'original_image_key': original_s3_key,
                    'thumbnail_image_key': thumbnail_s3_key, # Use placeholder for now
                    'upload_timestamp': int(time.time()),
                    'is_public': True
                }
            )
            print(f"Added metadata for {original_filename} to {dynamodb_metadata_table_name}")

        except requests.exceptions.RequestException as e:
            print(f"Error fetching image: {e}")
        except Exception as e:
            print(f"Error processing image {i+1}: {e}")

    print("Seeding complete.")

if __name__ == '__main__':
    populate_gallery_with_dummy_images(num_images=10)