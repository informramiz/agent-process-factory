# SHOP-12: Save items for later from the cart

Made up. The file paths and commands belong to an imaginary shop, so there are no proof files and the proof check refuses this page as it stands.

Status: queued
Source: Jira SHOP-12, `examples/save-for-later/ticket.md`

## Goal
A signed-in shopper can move a cart item to a saved list and move it back.

## In
- "Save for later" on each cart line.
- "Saved for later" list under the cart, with "Move to cart".
- Saved items are stored on the server and left out of the total.
- Moving back an item that's already in the cart adds the quantities (comment from the shop owner).

## Out
- Guest carts stay as they are.
- No change to checkout, prices or stock rules.

## Open questions
- The saved item is now out of stock: what happens? -> It stays saved and "Move to cart" is disabled with "Out of stock" (answer from the user).
- Which price shows on a saved item? -> Today's price (answer from the user).

## Decisions
- PM decided: a saved item belongs to the account; one row per product variant.
- Builder may decide: internal names and component split.

## Risks and proofs

| Risk | Proof | What it checks |
|---|---|---|
| Saved items are lost on reload | p1-stored | API test: save, read again from the database |
| Saved items still count in the total | p2-total | unit test: the total leaves them out |
| Moving back makes a duplicate line | p3-merge | unit test: quantities add into one line |
| A shopper reaches another shopper's saved items | p4-owner | API test: another account is refused |
| An out-of-stock item gets into the cart | p5-stock | API test: the move is refused |
| Guests see the new button | p6-guest | UI test: no button when signed out |

## Files and commands
- Likely files: `src/cart/total.ts`, `src/cart/saved.ts`, `src/api/saved.ts`, `src/ui/CartPage.tsx`
- Test command: `npm test`

Review depth: user data is involved, so normal feature review plus a security review.
