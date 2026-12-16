import {
  Car,
  ChefHat,
  Compass,
  Droplets,
  Footprints,
  Heart,
  Home,
  Moon,
  Move,
  Pill,
  Shirt,
  ShoppingBag,
  Utensils,
} from "lucide-react";

import type { NeedIconName } from "./labels";

interface NeedIconProps {
  name: NeedIconName;
  className?: string;
}

export function NeedIcon({ name, className = "size-6 shrink-0" }: NeedIconProps) {
  switch (name) {
    case "droplets":
      return <Droplets className={className} aria-hidden="true" />;
    case "shirt":
      return <Shirt className={className} aria-hidden="true" />;
    case "move":
      return <Move className={className} aria-hidden="true" />;
    case "footprints":
      return <Footprints className={className} aria-hidden="true" />;
    case "utensils":
      return <Utensils className={className} aria-hidden="true" />;
    case "pill":
      return <Pill className={className} aria-hidden="true" />;
    case "moon":
      return <Moon className={className} aria-hidden="true" />;
    case "compass":
      return <Compass className={className} aria-hidden="true" />;
    case "home":
      return <Home className={className} aria-hidden="true" />;
    case "chef-hat":
      return <ChefHat className={className} aria-hidden="true" />;
    case "shopping-bag":
      return <ShoppingBag className={className} aria-hidden="true" />;
    case "car":
      return <Car className={className} aria-hidden="true" />;
    case "heart":
      return <Heart className={className} aria-hidden="true" />;
  }
}
