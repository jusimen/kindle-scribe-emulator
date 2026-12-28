#pragma once

// Original short texts for exercising pagination and font rendering.
enum { BOOK_COUNT = 4, PAGES = 4 };

static const struct {
    const char *title, *author;
    const char *pages[PAGES];
} books[BOOK_COUNT] = {
    {"The Long Trail",
     "Clara West",
     {"At the mouth of the valley a little wooden sign pointed into the trees. The paint had "
      "washed away long ago. Under the arrow someone had cut a single word into the wood. North.",
      "The trail climbed out of the pines before dawn. From the ridge we could see the lake below, "
      "still as a pane of old glass. A bright seam opened on the horizon. For the first time in "
      "three days we could see the pass.",
      "We reached the hut in an hour. On a hook beside the door hung a small brass key, and inside "
      "we found a table set for two. A kettle was singing softly on the stove.",
      "My brother stood at the far window. He had grown a beard since spring. He turned and "
      "grinned at the mud on our boots. I knew then why he had sent us the long way round."}},
    {"Low Tide",
     "Elias Reed",
     {"Each morning at six I took the boat out to the light. The crossing took nine minutes in "
      "fair weather. On the tenth day the water was so low that I had to walk.",
      "The bed of the channel was full of small surprises. A blue cup with a broken handle. A "
      "bicycle. The iron ribs of a boat that nobody in town remembered.",
      "Halfway across, my boot caught on a length of rope. I pulled until a bell broke through the "
      "sand. Its surface was green, its lip worn thin.",
      "That evening I hung the bell on the porch. When the sea breeze came, every dog in the "
      "village came running down to the shore."}},
    {"Forma",
     "Noa Klein",
     {"Start with a square of paper. Fold one corner to its opposite and draw a line along the "
      "crease. You have given the page a horizon.",
      "Set a circle on the line. Let its edge touch the fold. If the circle is small enough it "
      "will look like a sun. Make it larger and the line becomes a table.",
      "Now fill the circle with ink. Turn the sheet so the crease stands upright. A moment ago the "
      "circle sat quietly. Now it appears to be falling.",
      "Leave the paper on a windowsill. Tomorrow the light will come through the back and the fold "
      "will be the first thing you see."}},
    {"The Orchard",
     "Mara Vale",
     {"My grandmother numbered her apple trees. One through eight stood in a neat row along the "
      "fence. Nine was on the other side of the river.",
      "Every September she packed a red tin with bread and cheese and walked to the ferry. She "
      "paid for two crossings and a basket of fruit.",
      "The ferryman remembered her as a girl. Together they had planted the seeds of a single "
      "apple, one half on each bank of the river.",
      "Of all the trees on the far bank only one took root. It bore small yellow apples that "
      "tasted of honey. She saved the first one for him."}}};
