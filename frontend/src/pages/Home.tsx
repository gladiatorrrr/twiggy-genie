import { useEffect, useMemo, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router";
import { Bike, MapPin, MessageSquareText, ShieldCheck, TriangleAlert } from "lucide-react";

import { Banners, type Banner } from "../components/Banners";
import { Composer } from "../components/Composer";
import { Rating } from "../components/Food";
import { CoinsArt, FoodArt, LampArt, MoonArt, ShieldArt } from "../components/FoodArt";
import { DishCard } from "../components/Results";
import { TopBar } from "../components/TopBar";
import { ALLERGEN_LABELS, api, DIET_LABELS, type User } from "../lib/api";
import { useAuth } from "../lib/auth";
import { abortDictation, dictationSupported, loadVoiceLang, saveVoiceLang, type SpeechLang } from "../lib/dictation";
import { usualFrom } from "../lib/format";
import { leaveSavedChat, openPastChat, pastChats, type PastChat } from "../lib/history";
import { CUISINES, isNight, loadHome, type HomeFood, type NearbyRestaurant } from "../lib/home";
import { cuisineArt, menuMessage } from "../lib/results";
import { useReadAloud } from "../lib/speech";
import { suggestionsFor } from "../lib/suggestions";

const NEARBY = 6;
const hours = (r: NearbyRestaurant) => r.openHours?.replace("-", " to ") ?? "";

function RestaurantRow({ restaurant, onOpen }: { restaurant: NearbyRestaurant; onOpen: () => void }) {
  const closed = restaurant.openNow === false;
  return (
    <button type="button" className={`nearby tap ${closed ? "nearby-closed" : ""}`} aria-label={`Open the menu of ${restaurant.name}`} onClick={onOpen}>
      <span className="nearby-art" style={{ background: cuisineArt(restaurant.cuisine).background }}>
        <FoodArt cuisine={restaurant.cuisine} />
      </span>
      <span className="nearby-body">
        <strong>{restaurant.name}</strong>
        <span className="nearby-line">
          <Rating value={restaurant.rating} /> {restaurant.cuisine}
        </span>
        <span className="nearby-line muted">
          {restaurant.distanceKm !== null && (
            <>
              <MapPin size={13} aria-hidden="true" /> {restaurant.distanceKm} km
            </>
          )}
          {restaurant.eta !== null && (
            <>
              <Bike size={14} aria-hidden="true" /> from {restaurant.eta} min
            </>
          )}
        </span>
        <span className={`pill ${closed ? "pill-closed" : "pill-open"}`}>
          {closed ? `Closed now${hours(restaurant) && ` · ${hours(restaurant)}`}` : "Open now"}
        </span>
      </span>
    </button>
  );
}

/** What the search checked, said exactly: tags, not a promise that a dish is safe. */
function checked(user: User): string {
  const known = user.allergens.map((a) => (ALLERGEN_LABELS[a] ?? a).toLowerCase());
  return `Fits your ${DIET_LABELS[user.diet].toLowerCase()} diet${known.length ? `, no ${known.join(" or ")} in the tags` : ""}`;
}

export function Home() {
  const { user: signedIn } = useAuth();
  const user = signedIn!;
  const navigate = useNavigate();
  const [food, setFood] = useState<HomeFood | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [usual, setUsual] = useState<string | null>(null);
  const [allNearby, setAllNearby] = useState(false);
  const { key } = useLocation();
  const past = useMemo(() => pastChats(user.id), [user.id, key]); // the logo, on this page too, adds one
  const [voiceLang, setVoiceLang] = useState(loadVoiceLang);
  const speaker = useReadAloud(); // the choice; the chat page does the speaking
  const micRef = useRef<HTMLButtonElement>(null);

  // Again when the profile changes: other dishes may fit.
  const profile = JSON.stringify([user.city, user.diet, user.allergens]);
  useEffect(() => {
    let current = true;
    setFailed(false);
    setFood(null);
    loadHome().then(
      (found) => current && setFood(found),
      () => current && setFailed(true),
    );
    return () => {
      current = false;
    };
  }, [attempt, profile]);
  useEffect(() => {
    let current = true;
    api.orders(10).then((orders) => current && setUsual(usualFrom(orders)[0] ?? null), () => undefined);
    return () => {
      current = false;
      abortDictation();
    };
  }, []);

  /** Every tap on this page is a message in a new chat; the chat page sends it. */
  const ask = (text: string) => {
    leaveSavedChat(user.id);
    navigate("/chat", { state: { ask: text } });
  };
  const reopen = (chat: PastChat) => {
    openPastChat(user.id, chat);
    navigate("/chat");
  };

  const suggestions = suggestionsFor(user.city);
  const budgetIdea = suggestions.find((s) => /for two under/.test(s.text)) ?? suggestions[0];
  const fixed: Banner[] = [
    ...(dictationSupported()
      ? [
          {
            key: "voice",
            title: "Say it. Genie finds it.",
            text: "Speak in English or Hindi. You check the words before sending.",
            action: "Order by voice",
            art: <LampArt />,
            onAction: () => {
              micRef.current?.scrollIntoView?.({ block: "center" });
              if (micRef.current?.getAttribute("aria-pressed") === "false") micRef.current.click(); // only fills the box
            },
          },
        ]
      : []),
    {
      key: "safe",
      title: "Picks that fit you",
      text: "Code checks every dish's tags against your diet and allergies.",
      action: "Show my picks",
      art: <ShieldArt />,
      onAction: () => ask("Show me the top rated dishes for my diet and allergies"),
    },
    {
      key: "budget",
      title: "Set a limit. Genie sticks to it.",
      text: `Try “${budgetIdea.text}”.`,
      action: "Ask that",
      art: <CoinsArt />,
      onAction: () => ask(budgetIdea.text),
    },
  ];
  // These two arrive after loading, so they go second: the banner on screen does not jump.
  const later: Banner[] = [];
  if (usual)
    later.push({
      key: "usual",
      title: `Your usual from ${usual}?`,
      text: "Order it again. Genie still asks before placing it.",
      action: "Get my usual",
      art: <FoodArt cuisine="North Indian" />,
      onAction: () => ask(`My usual from ${usual}, please`),
    });
  if (food?.lateOpen && isNight())
    later.push({
      key: "late",
      title: "Hungry at night?",
      text: "Some kitchens near you are open past midnight.",
      action: "See what's open",
      art: <MoonArt />,
      onAction: () => ask("Show me dishes from kitchens that are open now"),
    });
  const banners = [fixed[0], ...later, ...fixed.slice(1)];

  return (
    <div className="app">
      <TopBar />
      <main className="home" aria-label="Home">
        <section className="home-hero">
          <div className="home-width">
            <h1>What are you hungry for{user.is_guest ? "" : `, ${user.name.split(" ")[0]}`}?</h1>
            <p>Tell Genie. It only orders when you say yes.</p>
          </div>
        </section>
        <div className="home-width home-content">
          <Composer
            busy={false}
            onSend={ask}
            placeholder={`Ask Genie for “${user.city === "Delhi" ? "Pav Bhaji" : "Dosa"}”…`}
            micRef={micRef}
            voiceLang={voiceLang}
            onVoiceLang={(lang: SpeechLang) => {
              saveVoiceLang(lang);
              setVoiceLang(lang);
            }}
            readAloud={speaker.readAloud}
            onToggleReadAloud={speaker.toggle}
          />
          <div className="try-asking">
            <span className="label">Try asking</span>
            {suggestions.map((idea) => (
              <button key={idea.text} type="button" className="chip tap" onClick={() => ask(idea.text)}>
                <span aria-hidden="true">{idea.emoji}</span> {idea.text}
              </button>
            ))}
          </div>

          <Banners banners={banners} />

          {past.length > 0 && (
            <section className="home-section" aria-labelledby="recent-title">
              <h2 id="recent-title">
                <MessageSquareText size={20} aria-hidden="true" /> Recent chats
              </h2>
              <ul className="past-chats">
                {past.slice(0, 4).map((chat) => (
                  <li key={chat.id}>
                    <button type="button" className="past-chat tap" onClick={() => reopen(chat)}>
                      {chat.title}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {failed ? (
            <div className="note note-error home-section" role="alert">
              <TriangleAlert size={16} aria-hidden="true" />
              <p>Could not load the kitchens near you. You can still ask Genie.</p>
              <button type="button" className="button small" onClick={() => setAttempt(attempt + 1)}>
                Load again
              </button>
            </div>
          ) : food === null ? (
            <div className="home-loading home-section" aria-busy="true" aria-label="Loading food near you">
              {Array.from({ length: 5 }, (_, i) => (
                <span key={i} className="skeleton skeleton-tile" />
              ))}
              {Array.from({ length: 5 }, (_, i) => (
                <span key={i} className="skeleton skeleton-dish" />
              ))}
            </div>
          ) : food.nearby.length === 0 ? (
            <p className="note home-section">No kitchen in {user.city} has a dish that fits your profile right now. Genie can help you look.</p>
          ) : (
            <>
              <section className="home-section" aria-labelledby="mood-title">
                <h2 id="mood-title">What's the mood?</h2>
                <p className="muted small">Cuisines in {user.city}</p>
                <div className="moods">
                  {food.cuisines.map((cuisine) => (
                    <button key={cuisine} type="button" className="mood tap" style={{ background: cuisineArt(cuisine).background }} onClick={() => ask(CUISINES[cuisine])}>
                      <FoodArt cuisine={cuisine} />
                      {cuisine}
                    </button>
                  ))}
                </div>
              </section>

              <section className="home-section" aria-labelledby="spotlight-title">
                <h2 id="spotlight-title">In the spotlight</h2>
                <p className="muted small spotlight-note">
                  <ShieldCheck size={14} aria-hidden="true" /> Top rated. {checked(user)}.
                </p>
                {user.other_allergens.length > 0 && (
                  <p className="note note-warn">
                    <TriangleAlert size={16} aria-hidden="true" />
                    Restaurants do not tag {user.other_allergens.join(", ")}. We hide dishes by name only, so check with the
                    restaurant before you order.
                  </p>
                )}
                <div className="spotlight" role="group" aria-label="Top rated dishes" tabIndex={0}>
                  {food.spotlight.map((dish) => (
                    <DishCard key={dish.id} dish={dish} busy={false} onSend={ask} closed={dish.closed} />
                  ))}
                </div>
              </section>

              <section className="home-section" aria-labelledby="nearby-title">
                <h2 id="nearby-title">Restaurants near you</h2>
                <p className="muted small">
                  {food.nearby.length} {food.nearby.length === 1 ? "kitchen" : "kitchens"} with something for you
                </p>
                <div className="nearby-grid" id="nearby-grid">
                  {(allNearby ? food.nearby : food.nearby.slice(0, NEARBY)).map((r) => (
                    <RestaurantRow key={r.id} restaurant={r} onOpen={() => ask(menuMessage(r))} />
                  ))}
                </div>
                {food.nearby.length > NEARBY && (
                  <button type="button" className="button show-all" aria-expanded={allNearby} aria-controls="nearby-grid" onClick={() => setAllNearby(!allNearby)}>
                    {allNearby ? "Show fewer" : `Show all ${food.nearby.length}`}
                  </button>
                )}
              </section>
            </>
          )}
        </div>
      </main>
    </div>
  );
}
