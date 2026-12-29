from decimal import Decimal, InvalidOperation
from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.http import HttpResponseRedirect
from django.shortcuts import get_object_or_404, render
from django.urls import reverse

from .models import Bid, Category, Comment, Listing, User


def index(request):
    listings = Listing.objects.filter(is_active=True).order_by("-created_at")
    return render(request, "auctions/index.html", {
        "listings": listings,
        "heading": "Active Listings",
    })


def login_view(request):
    if request.method == "POST":
        username = request.POST["username"]
        password = request.POST["password"]
        user = authenticate(request, username=username, password=password)
        if user is not None:
            login(request, user)
            return HttpResponseRedirect(reverse("index"))
        return render(request, "auctions/login.html", {
            "message": "Invalid username and/or password."
        })
    return render(request, "auctions/login.html")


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
            return render(request, "auctions/register.html", {
                "message": "Passwords must match."
            })
        try:
            user = User.objects.create_user(username, email, password)
            user.save()
        except IntegrityError:
            return render(request, "auctions/register.html", {
                "message": "Username already taken."
            })
        login(request, user)
        return HttpResponseRedirect(reverse("index"))
    return render(request, "auctions/register.html")


@login_required
def create_listing(request):
    if request.method == "POST":
        title = request.POST.get("title", "").strip()
        description = request.POST.get("description", "").strip()
        image_url = request.POST.get("image_url", "").strip() or None
        category_id = request.POST.get("category")

        try:
            starting_bid = Decimal(request.POST.get("starting_bid", "0"))
            if starting_bid <= 0:
                raise InvalidOperation
        except InvalidOperation:
            return render(request, "auctions/create.html", {
                "categories": Category.objects.all(),
                "error": "Enter a valid positive starting bid.",
            })

        category = Category.objects.filter(pk=category_id).first() if category_id else None
        listing = Listing.objects.create(
            title=title,
            description=description,
            starting_bid=starting_bid,
            image_url=image_url,
            category=category,
            owner=request.user,
        )
        return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))

    return render(request, "auctions/create.html", {
        "categories": Category.objects.all(),
    })


def listing_detail(request, listing_id):
    listing = get_object_or_404(Listing, pk=listing_id)
    in_watchlist = request.user.is_authenticated and listing.watchers.filter(pk=request.user.pk).exists()
    highest_bid = listing.bids.order_by("-amount").first()
    is_winner = (
        request.user.is_authenticated
        and not listing.is_active
        and listing.winner_id == request.user.pk
    )
    return render(request, "auctions/listing.html", {
        "listing": listing,
        "in_watchlist": in_watchlist,
        "bids_count": listing.bids.count(),
        "highest_bid": highest_bid,
        "comments": listing.comments.order_by("-created_at"),
        "is_owner": request.user.is_authenticated and listing.owner_id == request.user.pk,
        "is_winner": is_winner,
    })


@login_required
def toggle_watchlist(request, listing_id):
    listing = get_object_or_404(Listing, pk=listing_id)
    if listing.watchers.filter(pk=request.user.pk).exists():
        listing.watchers.remove(request.user)
    else:
        listing.watchers.add(request.user)
    return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))


@login_required
def place_bid(request, listing_id):
    listing = get_object_or_404(Listing, pk=listing_id)
    if not listing.is_active:
        messages.error(request, "This auction is already closed.")
        return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))

    try:
        amount = Decimal(request.POST.get("amount", "0"))
    except InvalidOperation:
        messages.error(request, "Invalid bid amount.")
        return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))

    has_bids = listing.bids.exists()
    current = listing.current_price()
    valid = (amount >= current) if not has_bids else (amount > current)

    if not valid:
        messages.error(request, f"Bid must be higher than current price ({current}).")
        return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))

    Bid.objects.create(listing=listing, user=request.user, amount=amount)
    messages.success(request, "Your bid has been placed.")
    return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))


@login_required
def close_auction(request, listing_id):
    listing = get_object_or_404(Listing, pk=listing_id)
    if listing.owner_id != request.user.pk:
        messages.error(request, "Only the owner can close this auction.")
        return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))

    highest_bid = listing.bids.order_by("-amount").first()
    listing.is_active = False
    if highest_bid:
        listing.winner = highest_bid.user
    listing.save()
    messages.success(request, "Auction closed.")
    return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))


@login_required
def add_comment(request, listing_id):
    listing = get_object_or_404(Listing, pk=listing_id)
    text = request.POST.get("text", "").strip()
    if text:
        Comment.objects.create(listing=listing, user=request.user, text=text)
    return HttpResponseRedirect(reverse("listing_detail", args=[listing.id]))


@login_required
def watchlist(request):
    listings = request.user.watchlist.order_by("-created_at")
    return render(request, "auctions/index.html", {
        "listings": listings,
        "heading": "Watchlist",
    })


def categories(request):
    return render(request, "auctions/categories.html", {
        "categories": Category.objects.all(),
    })


def category_listings(request, category_id):
    category = get_object_or_404(Category, pk=category_id)
    listings = Listing.objects.filter(category=category, is_active=True).order_by("-created_at")
    return render(request, "auctions/index.html", {
        "listings": listings,
        "heading": f"Category: {category.name}",
    })


@login_required
def winnings(request):
    listings = Listing.objects.filter(winner=request.user, is_active=False).order_by("-created_at")
    return render(request, "auctions/index.html", {
        "listings": listings,
        "heading": "My Winnings",
    })