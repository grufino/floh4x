import re
import subprocess
import sys

import requests


def get_cdn_url(cdn_video_id):
    try:
        response = requests.get(
            url=f"https://api.flograppling.com/api/right-rail/videos/{cdn_video_id}",
        )
        print(f'Response HTTP Status Code: {response.status_code}')
    except requests.exceptions.RequestException:
        print('HTTP Request failed')
        sys.exit(1)

    data = response.json()['data']['source_video']

    # Try to construct direct CDN URL (bypasses transmit.live protection)
    asset_source = data.get('asset', {}).get('source', '') or data.get('asset', {}).get('path', '')
    time_boundaries = data.get('live_time_boundaries', {})

    if asset_source and time_boundaries:
        # Extract stream ID from asset source URL
        # Pattern: https://d17cyqyz9yhmep.cloudfront.net/streams/{stream_id}/images/...
        match = re.search(r'/streams/(\d+)/', asset_source)
        if match:
            stream_id = match.group(1)
            time_in = time_boundaries.get('in')
            time_out = time_boundaries.get('out')
            if time_in and time_out:
                direct_url = f"https://d17cyqyz9yhmep.cloudfront.net/streams/{stream_id}/playlist_{time_in}_{time_out}.m3u8"
                print(f'Using direct CDN URL: {direct_url}')
                return direct_url, stream_id, time_in, time_out

    # Fall back to playlist URL from API
    playlist_url = data.get('playlist')
    print(f'Using API playlist URL: {playlist_url}')
    return playlist_url, None, None, None


def verify_output(output_file):
    """Verify the output file has both video and audio streams."""
    probe_cmd = [
        'ffprobe', '-v', 'error',
        '-show_entries', 'stream=codec_type',
        '-of', 'csv=p=0',
        output_file
    ]
    result = subprocess.run(probe_cmd, capture_output=True, text=True)
    streams = result.stdout.strip().split('\n')

    has_video = 'video' in streams
    has_audio = 'audio' in streams

    if not has_video:
        print('ERROR: Output file is missing video stream!')
        return False
    if not has_audio:
        print('ERROR: Output file is missing audio stream!')
        return False

    print(f'Verified: video={has_video}, audio={has_audio}')
    return True


if __name__ == '__main__':
    url = sys.argv[1]
    location_to_save = url.split('/')[4]
    video_id = re.findall(r'\d+', url)[0]
    cdn_url, stream_id, time_in, time_out = get_cdn_url(video_id)

    output_file = f'{location_to_save}.mp4'

    # Try direct CDN download first
    if stream_id:
        # Use 3000kbps (720p) stream for reliability - 5000kbps can get rate limited
        video_url = f"https://d17cyqyz9yhmep.cloudfront.net/streams/{stream_id}/a/3000/chunklist_vo_{time_in}_{time_out}.m3u8"
        audio_url = f"https://d17cyqyz9yhmep.cloudfront.net/streams/{stream_id}/a/3000/chunklist_audio_{time_in}_{time_out}.m3u8"

        command = f'ffmpeg -i "{video_url}" -i "{audio_url}" -c copy -bsf:a aac_adtstoasc {output_file}'
        print(f'Downloading 720p stream...')
    else:
        command = f'ffmpeg -i "{cdn_url}" -c copy -bsf:a aac_adtstoasc {output_file}'

    result = subprocess.call(command, shell=True)

    if result != 0:
        print('Error: ffmpeg failed')
        sys.exit(1)

    # Verify the output
    if not verify_output(output_file):
        print('Download completed but verification failed!')
        sys.exit(1)

    print(f'Successfully saved FloGrappling video as {output_file}')
