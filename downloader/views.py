# import os
# import tempfile
# from urllib.parse import urlparse

# from django.http import JsonResponse, FileResponse, HttpResponseBadRequest
# from django.views.decorators.csrf import csrf_exempt
# from django.views.decorators.http import require_POST, require_GET
# from pytube import Playlist

# import yt_dlp
# import json


# def _is_valid_url(url: str) -> bool:
#     try:
#         parsed = urlparse(url)
#         return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
#     except Exception:
#         return False


# def _extract_video_info(url: str):
#     ydl_opts = {
#         "quiet": True,
#         "skip_download": True,
#     }

#     # Optionally use a cookies file if configured via env var.
#     # This is needed for some YouTube videos that require login / bot verification.
#     cookie_file = os.getenv("YTDLP_COOKIE_FILE")
#     if cookie_file and os.path.exists(cookie_file):
#         ydl_opts["cookiefile"] = cookie_file

#     with yt_dlp.YoutubeDL(ydl_opts) as ydl:
#         return ydl.extract_info(url, download=False)


# @csrf_exempt
# @require_POST
# def analyze_url(request):
#     url = request.POST.get("url") or (
#         getattr(request, "body", b"") and getattr(request, "content_type", "").startswith("application/json")
#     )

#     if request.content_type == "application/json":
#         import json

#         try:
#             data = json.loads(request.body.decode("utf-8"))
#             url = data.get("url")
#         except Exception:
#             return JsonResponse({"error": "Invalid JSON body"}, status=400)

#     if not url or not _is_valid_url(url):
#         return JsonResponse({"error": "Invalid or missing URL"}, status=400)

#     try:
#         info = _extract_video_info(url)
#     except yt_dlp.utils.DownloadError as e:
#         detail = str(e)

#         # Handle common YouTube bot-check / login-required message more explicitly
#         if "Sign in to confirm you’re not a bot" in detail or "Sign in to confirm you're not a bot" in detail:
#             return JsonResponse(
#                 {
#                     "error": "YouTube is blocking this request",
#                     "detail": detail,
#                     "hint": "This video requires authentication / bot verification. Configure a YouTube cookies file on the server and set the YTDLP_COOKIE_FILE env var if you need to support such videos.",
#                 },
#                 status=403,
#             )

#         return JsonResponse({"error": "Failed to retrieve video information", "detail": detail}, status=400)
#     except Exception as e:
#         return JsonResponse({"error": "Unexpected error while analyzing URL", "detail": str(e)}, status=500)

#     formats_data = []
#     for f in info.get("formats", []):
#         if not f.get("url"):
#             continue
#         fmt_type = "audio" if f.get("vcodec") == "none" else ("video" if f.get("acodec") == "none" else "video+audio")
#         formats_data.append(
#             {
#                 "format_id": f.get("format_id"),
#                 "ext": f.get("ext"),
#                 "resolution": f.get("format_note") or f"{f.get('width', '')}x{f.get('height', '')}",
#                 "filesize": f.get("filesize") or f.get("filesize_approx"),
#                 "fps": f.get("fps"),
#                 "tbr": f.get("tbr"),
#                 "vcodec": f.get("vcodec"),
#                 "acodec": f.get("acodec"),
#                 "type": fmt_type,
#             }
#         )

#     response_data = {
#         "id": info.get("id"),
#         "title": info.get("title"),
#         "thumbnail": info.get("thumbnail"),
#         "duration": info.get("duration"),
#         "uploader": info.get("uploader"),
#         "channel": info.get("channel"),
#         "webpage_url": info.get("webpage_url", url),
#         "formats": formats_data,
#     }

#     return JsonResponse(response_data)


# @csrf_exempt
# @require_GET
# def download_format(request):
#     url = request.GET.get("url")
#     format_id = request.GET.get("format_id")
#     media_type = request.GET.get("media_type")  # optional: "audio", "video", or "both"
#     custom_filename = request.GET.get("filename")  # e.g. "my_video.mp4" or "my_video"
#     subfolder = request.GET.get("subfolder")  # e.g. "music", "movies"

#     if not url or not _is_valid_url(url):
#         return JsonResponse({"error": "Invalid or missing URL"}, status=400)

#     # If format_id is not provided, auto-select one based on media_type using yt_dlp info.
#     if not format_id:
#         try:
#             info = _extract_video_info(url)
#         except yt_dlp.utils.DownloadError as e:
#             return JsonResponse({"error": "Failed to retrieve video information", "detail": str(e)}, status=400)
#         except Exception as e:
#             return JsonResponse({"error": "Unexpected error while analyzing for download", "detail": str(e)}, status=500)

#         formats = info.get("formats", []) or []

#         def pick_best(candidates):
#             # sort by tbr/abr descending and pick first
#             return max(
#                 candidates,
#                 key=lambda f: (f.get("tbr") or f.get("abr") or 0),
#             ) if candidates else None

#         chosen = None
#         media_type = (media_type or "both").lower()

#         if media_type == "audio":
#             audio_formats = [f for f in formats if f.get("vcodec") == "none"]
#             chosen = pick_best(audio_formats)
#         elif media_type == "video":
#             video_only = [f for f in formats if f.get("acodec") == "none" and f.get("vcodec") != "none"]
#             chosen = pick_best(video_only)
#         else:  # "both" or anything else -> prefer video+audio
#             both_av = [
#                 f
#                 for f in formats
#                 if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")
#             ]
#             chosen = pick_best(both_av)

#             # Fallbacks if no muxed format is available
#             if not chosen:
#                 chosen = pick_best(formats)

#         if not chosen or not chosen.get("format_id"):
#             return JsonResponse({"error": "Could not determine a suitable format to download"}, status=400)

#         format_id = chosen.get("format_id")

#     base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
#     videos_dir = os.path.join(base_dir, "videos")

#     if subfolder:
#         safe_subfolder = subfolder.replace("/", "").replace("\\", "")
#         videos_dir = os.path.join(videos_dir, safe_subfolder)

#     os.makedirs(videos_dir, exist_ok=True)

#     if custom_filename:
#         safe_name = custom_filename.replace("/", "").replace("\\", "")
#         if "." in safe_name:
#             outtmpl = os.path.join(videos_dir, safe_name)
#         else:
#             outtmpl = os.path.join(videos_dir, f"{safe_name}.%(ext)s")
#     else:
#         outtmpl = os.path.join(videos_dir, "%(title)s.%(ext)s")

#     ydl_opts = {
#         "format": format_id,
#         "outtmpl": outtmpl,
#         "quiet": True,
#     }

#     try:
#         with yt_dlp.YoutubeDL(ydl_opts) as ydl:
#             info = ydl.extract_info(url, download=True)
#             downloaded_path = ydl.prepare_filename(info)
#     except yt_dlp.utils.DownloadError as e:
#         return JsonResponse({"error": "Failed to download video", "detail": str(e)}, status=400)
#     except Exception as e:
#         return JsonResponse({"error": "Unexpected error while downloading", "detail": str(e)}, status=500)

#     if not os.path.exists(downloaded_path):
#         return JsonResponse({"error": "Downloaded file not found on server"}, status=500)

#     filename = os.path.basename(downloaded_path)

#     response = FileResponse(open(downloaded_path, "rb"), as_attachment=True, filename=filename)

#     return response



# @csrf_exempt
# @require_POST
# def youtubePlayList(request):
#     try:
#         # 1) Try to read JSON body first (Content-Type: application/json)
#         url = None
#         if request.content_type == "application/json":
#             try:
#                 payload = json.loads(request.body.decode("utf-8") or "{}")
#             except json.JSONDecodeError:
#                 return HttpResponseBadRequest("Invalid JSON")
#             url = payload.get("url")
#         else:
#             # 2) Fall back to regular form POST (x-www-form-urlencoded or form-data)
#             url = request.POST.get("url")

#         if not url:
#             return JsonResponse({"error": "Missing 'url' parameter"}, status=400)

#         if not _is_valid_url(url):
#             return JsonResponse({"error": "Invalid URL"}, status=400)

#         # Use yt_dlp to extract playlist information (more reliable than pytube for many playlists).
#         ydl_opts = {
#             "quiet": True,
#             "skip_download": True,
#             "extract_flat": True,  # we only need metadata, not full video details
#         }

#         cookie_file = os.getenv("YTDLP_COOKIE_FILE")
#         if cookie_file and os.path.exists(cookie_file):
#             ydl_opts["cookiefile"] = cookie_file

#         try:
#             with yt_dlp.YoutubeDL(ydl_opts) as ydl:
#                 info = ydl.extract_info(url, download=False)
#         except yt_dlp.utils.DownloadError as e:
#             return JsonResponse({"error": "Failed to retrieve playlist information", "detail": str(e)}, status=400)
#         except Exception as e:
#             return JsonResponse({"error": "Unexpected error while retrieving playlist", "detail": str(e)}, status=500)

#         entries = info.get("entries", []) or []

#         videos = []
#         for entry in entries:
#             # Each entry is a flat dict with minimal playlist info.
#             video_title = entry.get("title") or "<<unavailable or removed video>>"
#             video_id = entry.get("id") or ""
#             video_url = entry.get("url") or entry.get("webpage_url")
#             if video_id and not video_url:
#                 video_url = f"https://www.youtube.com/watch?v={video_id}"

#             videos.append(
#                 {
#                     "title": video_title,
#                     "id": video_id,
#                     "url": video_url,
#                 }
#             )

#         # print("entries= ")
#         tr = _extract_video_info(url)
#         # print("tr keys =", list(tr.keys()))
#         # print("tr values =",list(tr.get("thumbnails")))
#         # img=list(tr.get("thumbnails"))
#         # print("img =",img[0].get("url"))
#         # print("tr values =", list(tr.items()))

#         response = {
#             # "playlist_title": info.get("title") or "",
#             # ""
#             "video_count": len(videos),
#             "videos": videos,
#                 "id": info.get("id"),
#         "title": info.get("title"),
#         # "thumbnail": info.get("thumbnail"),
#         "thumbnail": list(info.get("thumbnails"))[0].get("url"),
#         # "duration": info.get("duration"),
#         "uploader": info.get("uploader"),
#         "channel": info.get("channel"),
#         "webpage_url": info.get("webpage_url", url),
#         # "formats": formats_data,
#         }
#         return JsonResponse(response, status=200)

#     except Exception as e:
#         # For real apps, log exception (logger.exception) instead of returning raw error.
#         return JsonResponse({"error": str(e)}, status=500)





# POST http://127.0.0.1:8000/api/analyze/
# Content-Type: application/json

# {
#   "url": "https://www.youtube.com/watch?v=H5FAxTBuNM8"
# }


# download
# Method: GET
# URL: http://127.0.0.1:8000/api/download/
# Params:
# url = https://www.youtube.com/watch?v=H5FAxTBuNM8
# format_id = 95  //chack format id from analyze api


# run 
# python manage.py runserver 8000


# https://youtube.com/playlist?list=PLEcnJg9vB0EFgOAjORfq3kRFFOCAKzRWc&si=co9wux7G1ZM2gcFU




# views.py
import os
import json
import logging
import mimetypes
from urllib.parse import urlparse

import requests
from django.http import (
    JsonResponse,
    FileResponse,
    StreamingHttpResponse,
    HttpResponseBadRequest,
    HttpResponseRedirect,
)
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST, require_GET
from django.utils.encoding import smart_str

import yt_dlp

# Optional import left from original file; remove if unused
from pytube import Playlist  # noqa: F401

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)


def _is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
    except Exception:
        return False


def _extract_video_info(url: str):
    """
    Use yt_dlp to extract info. Honors YTDLP_COOKIE_FILE env var if present.
    """
    ydl_opts = {
        "quiet": True,
        "skip_download": True,
    }

    cookie_file = os.getenv("YTDLP_COOKIE_FILE")
    if cookie_file and os.path.exists(cookie_file):
        ydl_opts["cookiefile"] = cookie_file

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        return ydl.extract_info(url, download=False)


@csrf_exempt
@require_POST
def analyze_url(request):
    """
    POST endpoint expecting either form-encoded 'url' or JSON body {"url": "..."}.
    Returns metadata + available formats.
    """
    url = None

    # Accept JSON body or form data
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body.decode("utf-8") or "{}")
            url = data.get("url")
        except Exception:
            return JsonResponse({"error": "Invalid JSON body"}, status=400)
    else:
        url = request.POST.get("url")

    if not url or not _is_valid_url(url):
        return JsonResponse({"error": "Invalid or missing URL"}, status=400)

    try:
        info = _extract_video_info(url)
    except yt_dlp.utils.DownloadError as e:
        detail = str(e)
        # Common youtube bot-check message handling
        if "Sign in to confirm you’re not a bot" in detail or "Sign in to confirm you're not a bot" in detail:
            return JsonResponse(
                {
                    "error": "YouTube is blocking this request",
                    "detail": detail,
                    "hint": "This video requires authentication / bot verification. Configure a YouTube cookies file on the server and set the YTDLP_COOKIE_FILE env var if you need to support such videos.",
                },
                status=403,
            )
        return JsonResponse({"error": "Failed to retrieve video information", "detail": detail}, status=400)
    except Exception as e:
        logger.exception("Unexpected error in analyze_url")
        return JsonResponse({"error": "Unexpected error while analyzing URL", "detail": str(e)}, status=500)

    formats_data = []
    for f in info.get("formats", []) or []:
        # skip entries without a usable URL
        if not f.get("url"):
            continue
        # determine type: audio, video, or video+audio
        fmt_type = "audio" if f.get("vcodec") == "none" else ("video" if f.get("acodec") == "none" else "video+audio")
        formats_data.append(
            {
                "format_id": f.get("format_id"),
                "ext": f.get("ext"),
                "resolution": f.get("format_note") or f"{f.get('width', '')}x{f.get('height', '')}",
                "filesize": f.get("filesize") or f.get("filesize_approx"),
                "fps": f.get("fps"),
                "tbr": f.get("tbr"),
                "vcodec": f.get("vcodec"),
                "acodec": f.get("acodec"),
                "type": fmt_type,
            }
        )

    # Safe thumbnail extraction (may not exist)
    thumbnail = info.get("thumbnail")
    if not thumbnail:
        thumbs = info.get("thumbnails") or []
        if thumbs and isinstance(thumbs, (list, tuple)) and isinstance(thumbs[0], dict):
            thumbnail = thumbs[0].get("url")

    response_data = {
        "id": info.get("id"),
        "title": info.get("title"),
        "thumbnail": thumbnail,
        "duration": info.get("duration"),
        "uploader": info.get("uploader"),
        "channel": info.get("channel"),
        "webpage_url": info.get("webpage_url", url),
        "formats": formats_data,
    }

    return JsonResponse(response_data)


@csrf_exempt
@require_GET
def download_format(request):
    """
    Streams the requested format directly to the browser (no persistent server-side file).
    Query parameters:
      - url (required)
      - format_id (optional) OR media_type (audio/video/both) to auto-pick
      - filename (optional) desired output filename (extension will be added if missing)
    """
    url = request.GET.get("url")
    format_id = request.GET.get("format_id")
    media_type = request.GET.get("media_type")  # optional: "audio", "video", or "both"
    custom_filename = request.GET.get("filename")

    if not url or not _is_valid_url(url):
        return JsonResponse({"error": "Invalid or missing URL"}, status=400)

    # Extract information to find formats
    try:
        info = _extract_video_info(url)
    except yt_dlp.utils.DownloadError as e:
        return JsonResponse({"error": "Failed to retrieve video information", "detail": str(e)}, status=400)
    except Exception as e:
        logger.exception("Unexpected error while analyzing for download")
        return JsonResponse({"error": "Unexpected error while analyzing for download", "detail": str(e)}, status=500)

    formats = info.get("formats", []) or []

    # If format_id not supplied, auto-pick based on media_type
    if not format_id:
        def pick_best(candidates):
            if not candidates:
                return None
            return max(candidates, key=lambda f: (f.get("tbr") or f.get("abr") or 0))

        media_type = (media_type or "both").lower()
        chosen = None

        if media_type == "audio":
            audio_formats = [f for f in formats if f.get("vcodec") == "none"]
            chosen = pick_best(audio_formats)
        elif media_type == "video":
            video_only = [f for f in formats if f.get("acodec") == "none" and f.get("vcodec") != "none"]
            chosen = pick_best(video_only)
        else:
            both_av = [f for f in formats if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")]
            chosen = pick_best(both_av)
            if not chosen:
                chosen = pick_best(formats)

        if not chosen:
            return JsonResponse({"error": "Could not determine a suitable format to download"}, status=400)

        format_id = chosen.get("format_id")

    # find the selected format object
    selected_format = None
    for f in formats:
        if str(f.get("format_id")) == str(format_id) or f.get("format_id") == format_id:
            selected_format = f
            break

    if not selected_format:
        return JsonResponse({"error": "Requested format_id not found"}, status=400)

    # Prefer to stream the direct URL field if available
    direct_url = selected_format.get("url")

    if not direct_url:
        # If direct URL not available, we could fallback to server-side download to temp file.
        # For simplicity, return error asking to allow server-side download (or update to fallback if you want).
        return JsonResponse({"error": "No direct URL available for the requested format. Server-side download fallback is not enabled."}, status=500)

    # Build filename for the browser
    title = info.get("title") or "download"
    ext = selected_format.get("ext") or ("mp3" if selected_format.get("acodec") == "none" else "mp4")
    if custom_filename:
        safe_name = custom_filename.replace("/", "").replace("\\", "")
        filename = safe_name if "." in safe_name else f"{safe_name}.{ext}"
    else:
        safe_title = "".join(c for c in title if c not in r'\/:*?"<>|').strip()
        filename = f"{safe_title}.{ext}"

    # Prepare headers for upstream request. Cookies may be required for some videos.
    headers = {"User-Agent": "yt-dlp/streaming-client"}
    # If you maintain cookies in a file and want to forward them, you could parse them and attach as 'Cookie' header here.
    # yt_dlp often returns signed URLs that work without forwarding cookies.

    try:
        upstream = requests.get(direct_url, headers=headers, stream=True, timeout=30)
    except requests.RequestException as e:
        logger.exception("Failed to fetch media from upstream")
        return JsonResponse({"error": "Failed to fetch media from upstream URL", "detail": str(e)}, status=502)

    if upstream.status_code != 200:
        # upstream might return 403/404 or require special header handling
        logger.warning("Upstream returned non-200 status: %s", upstream.status_code)
        # As an alternative, you could redirect the client to direct_url:
        # return HttpResponseRedirect(direct_url)
        return JsonResponse({"error": "Upstream responded with error", "status_code": upstream.status_code}, status=502)

    def stream_generator():
        try:
            for chunk in upstream.iter_content(chunk_size=8192):
                if chunk:
                    yield chunk
        finally:
            upstream.close()

    content_length = upstream.headers.get("Content-Length")
    content_type = upstream.headers.get("Content-Type") or mimetypes.guess_type(filename)[0] or "application/octet-stream"

    response = StreamingHttpResponse(stream_generator(), content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{smart_str(filename)}"'
    if content_length:
        response["Content-Length"] = content_length

    # Expose some metadata for client use if desired
    response["X-Original-Title"] = info.get("title", "")
    response["X-Original-ID"] = info.get("id", "")

    return response


@csrf_exempt
@require_POST
def youtubePlayList(request):
    """
    Accepts form POST or JSON body with 'url' pointing to a playlist.
    Returns a JSON list of videos with safe thumbnail extraction.
    """
    try:
        url = None
        if request.content_type == "application/json":
            try:
                payload = json.loads(request.body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                return HttpResponseBadRequest("Invalid JSON")
            url = payload.get("url")
        else:
            url = request.POST.get("url")

        if not url:
            return JsonResponse({"error": "Missing 'url' parameter"}, status=400)

        if not _is_valid_url(url):
            return JsonResponse({"error": "Invalid URL"}, status=400)

        ydl_opts = {
            "quiet": True,
            "skip_download": True,
            "extract_flat": True,
        }

        cookie_file = os.getenv("YTDLP_COOKIE_FILE")
        if cookie_file and os.path.exists(cookie_file):
            ydl_opts["cookiefile"] = cookie_file

        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as e:
            return JsonResponse({"error": "Failed to retrieve playlist information", "detail": str(e)}, status=400)
        except Exception as e:
            logger.exception("Unexpected error while retrieving playlist")
            return JsonResponse({"error": "Unexpected error while retrieving playlist", "detail": str(e)}, status=500)

        entries = info.get("entries", []) or []
        videos = []
        for entry in entries:
            video_title = entry.get("title") or "<<unavailable or removed video>>"
            video_id = entry.get("id") or ""
            video_url = entry.get("url") or entry.get("webpage_url")
            if video_id and not video_url:
                video_url = f"https://www.youtube.com/watch?v={video_id}"

            videos.append(
                {
                    "title": video_title,
                    "id": video_id,
                    "url": video_url,
                }
            )

        # Get richer info for playlist (thumbnails, etc.) - use _extract_video_info for more details
        # but careful: _extract_video_info on a large playlist may request full data.
        # Here we try to obtain safe thumbnail from the playlist info.
        thumbnail = None
        thumbs = info.get("thumbnails") or []
        if info.get("thumbnail"):
            thumbnail = info.get("thumbnail")
        elif thumbs and isinstance(thumbs, (list, tuple)):
            first = thumbs[0]
            if isinstance(first, dict):
                thumbnail = first.get("url")

        response = {
            "video_count": len(videos),
            "videos": videos,
            "id": info.get("id"),
            "title": info.get("title"),
            "thumbnail": thumbnail,
            "uploader": info.get("uploader"),
            "channel": info.get("channel"),
            "webpage_url": info.get("webpage_url", url),
        }
        return JsonResponse(response, status=200)

    except Exception as e:
        logger.exception("Unhandled exception in youtubePlayList")
        return JsonResponse({"error": str(e)}, status=500)
