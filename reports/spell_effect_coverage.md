# SRD 5.2.1 spell automation coverage

This is an **engineering triage**, not an official SRD classification. A spell can need more than one subsystem. Read the full source text before promoting a spell from `manual` to `effects`.

Catalog total: **339**. Executable: **33**. Manual: **306**.

## Executable spell names

Acid Arrow, Acid Splash, Bless, Burning Hands, Charm Person, Chromatic Orb, Circle of Death, Cone of Cold, Cure Wounds, Detect Magic, Eldritch Blast, False Life, Fire Bolt, Fireball, Heal, Healing Word, Hellish Rebuke, Ice Knife, Inflict Wounds, Lightning Bolt, Locate Object, Longstrider, Magic Missile, Mass Cure Wounds, Mass Healing Word, Meteor Swarm, Minor Illusion, Poison Spray, Sacred Flame, Scorching Ray, Shatter, Shield of Faith, Thunderwave

## Remaining manual spells and suggested next capabilities

### Resource And Casting (12)

Add safe spell-slot/upcast scaling, caster ability modifiers, components, and resource validation before converting healing/variable-cost spells.

Alter Self, Arcane Hand, Flame Blade, Greater Restoration, Lesser Restoration, Mass Heal, Power Word Heal, Prayer of Healing, Resurrection, Sorcerous Burst, Spiritual Weapon, True Resurrection

### Sustained Or Delayed (75)

Add persistent timed effects, concentration-linked expiry, recurring saves, start/end-turn triggers, and delayed damage.

Alarm, Barkskin, Befuddlement, Black Tentacles, Blindness/Deafness, Call Lightning, Calm Emotions, Charm Monster, Compulsion, Confusion, Contagion, Control Water, Detect Thoughts, Disguise Self, Divine Favor, Dominate Beast, Dominate Monster, Dominate Person, Dragon’s Breath, Earthquake, Ensnaring Strike, Entangle, Enthrall, Expeditious Retreat, Eyebite, Feather Fall, Fire Shield, Glibness, Greater Invisibility, Guidance, Haste, Heat Metal, Heroism, Hex, Hold Monster, Hold Person, Hunter’s Mark, Imprisonment, Invisibility, Irresistible Dance, Jump, Light, Mage Armor, Magic Weapon, Mind Blank, Mind Spike, Mirror Image, Moonbeam, Planar Binding, Produce Flame, Protection from Evil and Good, Ray of Enfeeblement, Rope Trick, Sanctuary, Searing Smite, Shining Smite, Sleep, Sleet Storm, Slow, Speak with Dead, Spider Climb, Spirit Guardians, Stoneskin, Storm of Vengeance, Sunbeam, Telepathic Bond, Tiny Hut, Tree Stride, Tsunami, Unseen Servant, Vampiric Touch, Warding Bond, Water Breathing, Wind Walk, Zone of Truth

### Summons And Creations (14)

Add typed summoned entities, terrain/object state, creation and equipment lifecycle; avoid inventing creature attacks.

Animate Dead, Animate Objects, Conjure Animals, Conjure Celestial, Conjure Elemental, Conjure Fey, Conjure Minor Elementals, Conjure Woodland Beings, Create Food and Water, Create Undead, Create or Destroy Water, Plane Shift, Summon Dragon, Teleport

### Targeting And Multiattack (2)

Add per-projectile attacks and damage, variable target/allocation rules, geometry, and explicit DM-confirmed targeting.

Arcane Sword, Prismatic Spray

### Conditions And Reactions (97)

Add event-driven status expiry, trigger-aware conditions, choice selection, and reaction timing.

Animal Friendship, Animal Messenger, Antipathy/Sympathy, Astral Projection, Awaken, Bane, Banishment, Beacon of Hope, Bestow Curse, Blade Barrier, Blight, Chain Lightning, Chill Touch, Cloudkill, Color Spray, Command, Contact Other Plane, Control Weather, Counterspell, Delayed Blast Fireball, Demiplane, Disintegrate, Dispel Evil and Good, Dissonant Whispers, Divine Word, Dream, Enlarge/Reduce, Faerie Fire, Faithful Hound, Fear, Find Steed, Finger of Death, Fire Storm, Flame Strike, Flaming Sphere, Flesh to Stone, Forcecage, Freedom of Movement, Freezing Sphere, Gaseous Form, Geas, Giant Insect, Glyph of Warding, Grease, Guardian of Faith, Guiding Bolt, Gust of Wind, Hallow, Harm, Heroes’ Feast, Hideous Laughter, Holy Aura, Hypnotic Pattern, Ice Storm, Incendiary Cloud, Insect Plague, Levitate, Magic Circle, Magic Jar, Magic Mouth, Major Image, Mass Suggestion, Meld into Stone, Mislead, Modify Memory, Phantasmal Force, Phantasmal Killer, Polymorph, Power Word Stun, Prismatic Wall, Protection from Poison, Ray of Frost, Ray of Sickness, Resilient Sphere, Reverse Gravity, Scrying, See Invisibility, Seeming, Sequester, Shocking Grasp, Silence, Starry Wisp, Stinking Cloud, Suggestion, Sunburst, Symbol, Telekinesis, True Polymorph, Vicious Mockery, Vitriolic Sphere, Wall of Fire, Wall of Ice, Wall of Stone, Wall of Thorns, Web, Weird, Wind Wall

### Narrative Or World (106)

Keep as DM-adjudicated until a discovery, travel, world-state, or social-interaction model exists.

Aid, Animal Shapes, Antilife Shell, Antimagic Field, Arcane Eye, Arcane Lock, Arcanist’s Magic Aura, Augury, Aura of Life, Blink, Blur, Clairvoyance, Clone, Commune, Commune with Nature, Comprehend Languages, Contingency, Continual Flame, Creation, Dancing Lights, Darkness, Darkvision, Daylight, Death Ward, Detect Evil and Good, Detect Poison and Disease, Dimension Door, Dispel Magic, Divination, Divine Smite, Druidcraft, Elementalism, Enhance Ability, Etherealness, Fabricate, Find Familiar, Find Traps, Find the Path, Floating Disk, Fly, Fog Cloud, Forbiddance, Foresight, Gate, Gentle Repose, Globe of Invulnerability, Goodberry, Guards and Wards, Hallucinatory Terrain, Identify, Illusory Script, Instant Summons, Knock, Legend Lore, Locate Animals or Plants, Locate Creature, Mage Hand, Magnificent Mansion, Maze, Mending, Message, Mirage Arcane, Misty Step, Move Earth, Nondetection, Pass without Trace, Passwall, Phantom Steed, Planar Ally, Plant Growth, Power Word Kill, Prestidigitation, Private Sanctum, Programmed Illusion, Project Image, Protection from Energy, Purify Food and Drink, Raise Dead, Regenerate, Reincarnate, Remove Curse, Resistance, Revivify, Secret Chest, Sending, Shapechange, Shield, Shillelagh, Silent Image, Simulacrum, Spare the Dying, Speak with Animals, Speak with Plants, Spike Growth, Stone Shape, Teleportation Circle, Thaumaturgy, Time Stop, Tongues, Transport via Plants, True Seeing, True Strike, Wall of Force, Water Walk, Wish, Word of Recall

### Other Manual (0)

Requires review of the source spell text to decide whether an effect graph can faithfully represent every relevant rule.

(none)

## Safety and scope

- An `effects` graph describes the implemented mechanical subset; room geometry and legal targets remain DM-controlled.
- Selected spell-slot scaling, ability modifiers, concentration and recurring/delayed effects have shared implementations; many catalog entries are still manual or require spell-specific rules.
- Do not convert multi-ray or multi-type damage spells to single-target/single-roll graphs: that changes outcomes.
- Treat `manual` as a required adjudication path, not as an error or invented automatic success.
