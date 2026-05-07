// script.js

document.addEventListener('DOMContentLoaded', () => {
    const uploadForm = document.getElementById('uploadForm');
    const imageUpload = document.getElementById('imageUpload');
    const uploadStatus = document.getElementById('uploadStatus');
    const imageGallery = document.getElementById('imageGallery');
    const darkModeToggle = document.getElementById('darkModeToggle');

    const uploadSection = document.getElementById('uploadSection');
    const gallerySection = document.getElementById('gallerySection');

    const API_BASE_PATH = 'https://grass-thomson-expertise-votes.trycloudflare.com';

    // Helper to always show UI since no auth
    function updateUI() {
        uploadSection.style.display = 'block';
        gallerySection.style.display = 'block';
    }

    // Function to fetch and display images
    async function fetchImages() {
        console.log('Fetching images...');
        try {
            const endpoint = `${API_BASE_PATH}/images`;
            const response = await fetch(endpoint);
            if (!response.ok) {
                throw new Error(`HTTP error! status: ${response.status}`);
            }
            const images = await response.json();
            
            imageGallery.innerHTML = ''; // Clear existing images

            if (images.length === 0) {
                imageGallery.innerHTML = '<p>No images yet. Upload some!</p>';
                return;
            }

            images.forEach(image => {
                const galleryItem = document.createElement('div');
                galleryItem.classList.add('gallery-item');
                galleryItem.innerHTML = `
                    <img src="${image.thumbnail_url}" alt="${image.original_image_key}">
                    <p>${image.original_image_key.split('/').pop()}</p>
                `;
                imageGallery.appendChild(galleryItem);
            });
            console.log('Images fetched and displayed.');

            // Apply Intersection Observer to gallery items after they are loaded
            const observerOptions = {
                root: null, // viewport
                rootMargin: '0px',
                threshold: 0.1 // Trigger when 10% of the item is visible
            };

            const observer = new IntersectionObserver((entries, observer) => {
                entries.forEach(entry => {
                    if (entry.isIntersecting) {
                        entry.target.classList.add('is-visible');
                    } else {
                        entry.target.classList.remove('is-visible'); // Fade out when scrolling away
                    }
                });
            }, observerOptions);

            document.querySelectorAll('.gallery-item').forEach(item => {
                observer.observe(item);
            });

        } catch (error) {
            console.error('Error fetching images:', error);
            imageGallery.innerHTML = '<p style="color: red;">Failed to load images.</p>';
        }
    }


    // Handle image upload form submission (remains largely the same, but now requires login)
    uploadForm.addEventListener('submit', async (event) => {
        event.preventDefault();
        uploadStatus.textContent = 'Uploading...';

        const files = imageUpload.files;
        if (files.length === 0) {
            uploadStatus.textContent = 'Please select files to upload.';
            return;
        }

        const formData = new FormData();
        for (let i = 0; i < files.length; i++) {
            formData.append('images', files[i]);
        }

        try {
            const response = await fetch(`${API_BASE_PATH}/upload`, {
                method: 'POST',
                // No need for Content-Type header with FormData, browser sets it
                body: formData,
            });

            const data = await response.json();
            if (response.ok) {
                uploadStatus.textContent = `Upload successful: ${data.message}`;
                imageUpload.value = ''; // Clear the file input
                fetchImages(true); // Refresh the gallery with authenticated images
            } else {
                uploadStatus.textContent = data.error || `Upload failed: ${response.statusText}`;
                uploadStatus.style.color = 'red';
            }

        } catch (error) {
            console.error('Error uploading images:', error);
            uploadStatus.textContent = `Upload failed: ${error.message}`;
            uploadStatus.style.color = 'red';
        }
    });

    // Initial load
    updateUI();
    fetchImages();

    // Dark Mode Toggle Logic
    function applyTheme(isDarkMode) {
        if (isDarkMode) {
            document.body.classList.add('dark-mode');
        } else {
            document.body.classList.remove('dark-mode');
        }
    }

    // Load saved theme preference or default to system preference
    const savedTheme = localStorage.getItem('theme');
    if (savedTheme === 'dark') {
        applyTheme(true);
        darkModeToggle.checked = true;
    } else if (savedTheme === 'light') {
        applyTheme(false);
        darkModeToggle.checked = false;
    } else if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) {
        // Default to system preference if no saved theme
        applyTheme(true);
        darkModeToggle.checked = true;
    } else {
        applyTheme(false);
        darkModeToggle.checked = false;
    }

    darkModeToggle.addEventListener('change', () => {
        if (darkModeToggle.checked) {
            applyTheme(true);
            localStorage.setItem('theme', 'dark');
        } else {
            applyTheme(false);
            localStorage.setItem('theme', 'light');
        }
    });
});
