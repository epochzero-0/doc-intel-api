# What went wrong on the way

Six problems from building this, what I tried, and the number that settled each one. Scores are in [`RESULTS.md`](RESULTS.md).

## The score that looked half decent

My first version was built the usual way. It cut each document into pieces of 800 characters, found the three closest to the
question, and gave them to GPT-4o with the document's first two. It was live, and I had no idea how often it was right. So I put
together 80 questions about seven travel policies and kept 40 aside as a test.

It got 15 right. That sounds poor but usable, until you see which 15. Ten were questions the policies don't answer, and it got
those by refusing. Of the 30 it could have answered, it got 5. An app that refused everything would have scored 10.

I expected to fix the prompt, because that's the easy part to change. First I went through 20 answerable questions it had refused
in the tuning set. In 12, the passage with the rule never reached the model. In 5 it did, but cut in half or without the heading
that says "not covered". Only in 3 did the model have everything and still refuse. So I started with how documents are read and
searched, and left the prompt for later.

## Finding "motorcycling" when someone says "scooter"

"I rented a scooter in Bali and crashed. Does my travel insurance pay?" The policies say motorcycling. The first version searched
by meaning only, and the two weren't close enough: on three policies, the rule never came up.

I added one step at a time and counted how many of 30 tuning questions had everything they needed in the first five passages.
Splitting documents by their headings and lists, not every 800 characters, took it from 12 to 17. Keyword search took it to 19.
Rewording the question the way a formal document would put it fixed two and broke two. Having a small model read the best 30
passages and rank them took it to 27.

By the score, rewording had done nothing, so I tried taking it out. That left 25, but the full search itself had moved between
27 and 26 when I ran it twice, so 30 questions couldn't settle it. The scooter question could. Without rewording, its rule wasn't
found on any of the three policies. With it, it was found on all three. It stayed. It adds between one and two seconds to a question.

## The rule was there and it still said it couldn't tell

With search fixed, the scooter question still got its rule in only 1 of 6 tries. The motorcycling exclusion was in front of the
model in every failing case I ran again. It listed the rule in its notes and never decided whether a scooter counts as
motorcycling. It also had only two choices, settled or not settled, so "excluded unless you have a licence" went down as not
settled.

Now it fills in a short checklist first: each rule, the document's own word for it, whether the ordinary meaning of that word
includes what the person describes, and what the rule does. Then it picks one of five outcomes, and one of them is "it depends on
these conditions". That took it to 9 of 9.

A later wording fixed two more questions and passed every condition I had set for keeping it. It also broke one I hadn't listed: a
cat's extra night at a pet hotel got the rule for hotel rooms. I dropped it.

## Two models, one point apart

With a new prompt, GPT-4o went from 17 to 24 right out of 40 on the tuning set and refused half as often. A much cheaper model,
`gpt-6-luna`, got 25. One point is nothing, since running the same model twice moved four questions.

The rest of the marks weren't close. GPT-4o gave 7 wrong or incomplete answers, and only 23 of its 40 were fully backed by the
passages they cited. The cheaper model gave 1, and 33 were backed. It got there by refusing more often, 14 times against 8, and in
12 of those 14 a passage was missing, which better search could fix. With an insurance policy, a refusal does less harm than a
confident wrong yes.

It also cost US$0.27 per 1,000 questions against US$5.36. I picked it, then fixed the search.

## A timeout that never fired

Every question should end within 45 seconds, even if OpenAI stops answering. Its library takes a timeout, so that looked like one
setting. But the timeout is per read, not per call: a server that sends one byte now and then never reaches it. Now each call
runs in its own thread, and the app stops waiting once the question's 40 seconds are used up. Against a fake server that never
answers, a question ended in 40.8 seconds.

Then I sent 45 at once, and 25 of them got a plain error page where they should have been told to try again in a minute. Each
waiting question was holding a database connection, and there were 15. With 40, between 0 and 5 of the 45 still failed. But the
server runs two copies of the app on 1 GB of memory, and that would mean 80 connections. I chose 20 each. The demo has a daily
budget, so it is unlikely to see 45 at once.

## A tiny file that fills the memory

Uploads had no limits, so a stranger could have sent a file big enough to stop the server. I set 5 MB and 100 pages, then made files
to get past that.

One was a Word document with a single table cell that says it is 300 million columns wide. Saying so takes one short line, so the
file is only 36 KB. But the library that reads Word files believes it, and builds a list with an entry for every column. Opening the
file used more than 1.2 GB of memory, and the whole server has 1 GB. It's a note that says "write this word 300 million times": the note
is short, the work isn't. A 52 KB PDF did something similar with time, and was still being read after a minute.

So a small file isn't always a cheap one. The app now checks how wide a table claims to be, and how much a page unpacks to, before it
reads either. Both files are refused in seconds, and all eight real documents still pass.

Someone could still find a trick I didn't think of, so the API also needed a memory limit of its own, to protect the database beside
it. I was going to set 600 MB. Then I measured on my laptop, and 36 uploads of real documents in a row reached 664 MB, because the
app held on to memory after each file. Handing it back after every file, and letting the app's threads share fewer pools of it,
brought that down to 539 MB. The largest files I allow went from 825 to 630 MB. It still creeps up a little with each round
([every round](runs/memory.csv)).

The limit is 700 MB, plus 300 MB on disk. To test it, I switched off the column check and uploaded the 300-million-column file. The
process reading it was killed and replaced within a second. For the next minute every one of 71 requests was answered, and the
database never restarted. The file itself stays marked as processing, which is a loose end.
