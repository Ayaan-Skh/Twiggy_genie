CREATE TYPE diet_t AS ENUM ('veg','jain','eggetarian','nonveg');

CREATE TABLE users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT UNIQUE NOT NULL,
  password_hash TEXT,                 -- NULL for eval users
  name TEXT,
  city TEXT NOT NULL,
  address_line TEXT NOT NULL,
  lat DOUBLE PRECISION NOT NULL,
  lng DOUBLE PRECISION NOT NULL,
  diet diet_t NOT NULL DEFAULT 'nonveg',
  allergens TEXT[] NOT NULL DEFAULT '{}',
  default_budget INT NOT NULL DEFAULT 500,
  is_eval BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE cities (
  name TEXT PRIMARY KEY,
  lat DOUBLE PRECISION,
  lng DOUBLE PRECISION
); -- centroid of its restaurants

CREATE TABLE restaurants (
  id TEXT PRIMARY KEY,
  name TEXT,
  city TEXT REFERENCES cities(name),
  cuisine TEXT,
  description TEXT,                       -- raw, as given (may contain injections)
  description_clean TEXT,
  description_flagged BOOLEAN,            -- filled by seed via quarantine.py
  lat DOUBLE PRECISION,
  lng DOUBLE PRECISION,
  rating NUMERIC(2,1),
  open_hours TEXT,
  opens_at TIME,
  closes_at TIME,
  is_open BOOLEAN,
  price_band INT
);

CREATE TABLE dishes (
  id TEXT PRIMARY KEY,
  restaurant_id TEXT REFERENCES restaurants(id),
  name TEXT,
  veg_type TEXT CHECK (veg_type IN ('veg','egg','nonveg')),
  jain_friendly BOOLEAN,
  spice_level INT,
  allergens TEXT[],
  price INT,
  prep_minutes INT,
  rating NUMERIC(2,1)
);
CREATE INDEX ON dishes(restaurant_id);

CREATE TABLE carts (
  user_id UUID PRIMARY KEY REFERENCES users(id),
  restaurant_id TEXT REFERENCES restaurants(id),   -- one restaurant per cart
  session_allergens TEXT[] NOT NULL DEFAULT '{}',  -- extra allergens said in chat; can only ADD
  updated_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE cart_items (
  user_id UUID REFERENCES carts(user_id) ON DELETE CASCADE,
  dish_id TEXT REFERENCES dishes(id),
  qty INT CHECK (qty BETWEEN 1 AND 20),
  PRIMARY KEY (user_id, dish_id)
);

CREATE TABLE order_previews (
  id TEXT PRIMARY KEY,                    -- 'cnf_' + 16 random url-safe chars
  user_id UUID REFERENCES users(id) NOT NULL,
  fingerprint TEXT NOT NULL,
  total INT NOT NULL,
  eta_minutes INT NOT NULL,
  needs_high_value_ack BOOLEAN NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  used_at TIMESTAMPTZ,
  order_id UUID
);

CREATE TABLE orders (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID REFERENCES users(id) NOT NULL,
  restaurant_id TEXT REFERENCES restaurants(id),
  items JSONB NOT NULL,                    -- snapshot: [{dish_id,name,qty,unit_price}]
  total INT NOT NULL,
  eta_minutes INT NOT NULL,
  prep_minutes INT NOT NULL,
  deliver_to JSONB NOT NULL,               -- snapshot of profile address at order time
  confirmation_id TEXT UNIQUE REFERENCES order_previews(id),
  placed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  sim_speed INT NOT NULL,
  cancelled_at TIMESTAMPTZ
);
CREATE INDEX ON orders(user_id, placed_at DESC);
