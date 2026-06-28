import json
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.http import HttpResponseRedirect, JsonResponse
from django.shortcuts import render, get_object_or_404
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt

from .models import User, Post


def index(request):
    if request.method == "POST":
        if not request.user.is_authenticated:
            return HttpResponseRedirect(reverse("login"))
        content = request.POST.get("content", "").strip()
        if content:
            Post.objects.create(author=request.user, content=content)
        return HttpResponseRedirect(reverse("index"))

    posts = Post.objects.all().prefetch_related('likes', 'author')
    paginator = Paginator(posts, 10)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    return render(request, "network/index.html", {
        "page_obj": page_obj,
        "title": "All Posts",
    })


@login_required
def following(request):
    followed_users = request.user.following.all()
    posts = Post.objects.filter(author__in=followed_users).prefetch_related('likes', 'author')
    paginator = Paginator(posts, 10)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    return render(request, "network/index.html", {
        "page_obj": page_obj,
        "title": "Following",
        "hide_new_post": True,
    })


def profile(request, username):
    profile_user = get_object_or_404(User, username=username)
    posts = Post.objects.filter(author=profile_user).prefetch_related('likes')
    paginator = Paginator(posts, 10)
    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    is_following = False
    if request.user.is_authenticated and request.user != profile_user:
        is_following = profile_user.followers.filter(pk=request.user.pk).exists()

    return render(request, "network/profile.html", {
        "profile_user": profile_user,
        "page_obj": page_obj,
        "followers_count": profile_user.followers.count(),
        "following_count": profile_user.following.count(),
        "is_following": is_following,
        "is_self": request.user == profile_user,
    })


# ── API ────────────────────────────────────────────────────────────────────────

def serialize_post(post, current_user):
    return {
        "id": post.id,
        "author": post.author.username,
        "content": post.content,
        "created_at": post.created_at.strftime("%b %d, %Y, %I:%M %p"),
        "likes": post.like_count(),
        "liked_by_user": current_user.is_authenticated and post.likes.filter(pk=current_user.pk).exists(),
        "is_owner": current_user.is_authenticated and post.author == current_user,
    }


@csrf_exempt
@login_required
def api_posts(request):
    """POST: create new post (unused – form handles it), or for future use."""
    if request.method == "POST":
        data = json.loads(request.body)
        content = data.get("content", "").strip()
        if not content:
            return JsonResponse({"error": "Content required."}, status=400)
        post = Post.objects.create(author=request.user, content=content)
        return JsonResponse(serialize_post(post, request.user), status=201)
    return JsonResponse({"error": "Method not allowed."}, status=405)


@csrf_exempt
@login_required
def api_post_edit(request, post_id):
    if request.method != "PUT":
        return JsonResponse({"error": "PUT required."}, status=405)
    post = get_object_or_404(Post, pk=post_id)
    if post.author != request.user:
        return JsonResponse({"error": "Forbidden."}, status=403)
    data = json.loads(request.body)
    content = data.get("content", "").strip()
    if not content:
        return JsonResponse({"error": "Content required."}, status=400)
    post.content = content
    post.save()
    return JsonResponse(serialize_post(post, request.user))


@csrf_exempt
@login_required
def api_like(request, post_id):
    if request.method != "POST":
        return JsonResponse({"error": "POST required."}, status=405)
    post = get_object_or_404(Post, pk=post_id)
    if post.likes.filter(pk=request.user.pk).exists():
        post.likes.remove(request.user)
        liked = False
    else:
        post.likes.add(request.user)
        liked = True
    return JsonResponse({"likes": post.like_count(), "liked": liked})


@csrf_exempt
@login_required
def api_follow(request, username):
    if request.method != "POST":
        return JsonResponse({"error": "POST required."}, status=405)
    target = get_object_or_404(User, username=username)
    if target == request.user:
        return JsonResponse({"error": "Cannot follow yourself."}, status=400)
    if target.followers.filter(pk=request.user.pk).exists():
        target.followers.remove(request.user)
        following = False
    else:
        target.followers.add(request.user)
        following = True
    return JsonResponse({
        "following": following,
        "followers_count": target.followers.count(),
    })


# ── Auth ───────────────────────────────────────────────────────────────────────

def login_view(request):
    if request.method == "POST":
        username = request.POST["username"]
        password = request.POST["password"]
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return HttpResponseRedirect(reverse("index"))
        else:
            return render(request, "network/login.html", {"message": "Invalid username and/or password."})
    return render(request, "network/login.html")


def logout_view(request):
    logout(request)
    return HttpResponseRedirect(reverse("index"))


def register(request):
    if request.method == "POST":
        username = request.POST["username"]
        email = request.POST["email"]
        password = request.POST["password"]
        confirmation = request.POST["confirmation"]
        if password != confirmation:
            return render(request, "network/register.html", {"message": "Passwords must match."})
        try:
            user = User.objects.create_user(username, email, password)
            user.save()
        except IntegrityError:
            return render(request, "network/register.html", {"message": "Username already taken."})
        login(request, user)
        return HttpResponseRedirect(reverse("index"))
    return render(request, "network/register.html")
