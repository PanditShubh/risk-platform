const rupees = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  maximumFractionDigits: 0,
});

export const time = (ts) => ts.slice(11, 16);

export function describe(event) {
  switch (event.event_type) {
    case "payment":
      return `Pays ${rupees.format(event.amount)} to ${event.payee_account}`;
    case "deposit":
      return `Deposits ${rupees.format(event.amount)} cash`;
    case "session":
      return "Opens the banking app";
    default:
      return "Opens a new account";
  }
}

// "Block + Case" becomes "block", used as a CSS class.
export const actionClass = (action) => action.toLowerCase().split(" ")[0];
