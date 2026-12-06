import adjust from "./adjust.png";
import back from "./back.png";
import bank from "./bank.png";
import barcode from "./barcode.png";
import bars from "./bars.png";
import bell from "./bell.png";
import bill from "./bill.png";
import box from "./box.png";
import cheque from "./cheque.png";
import count from "./count.png";
import gear from "./gear.png";
import grid from "./grid.png";
import history from "./history.png";
import id from "./id.png";
import inn from "./inn.png";
import invoice from "./invoice.png";
import journal from "./journal.png";
import key from "./key.png";
import lock from "./lock.png";
import order from "./order.png";
import out from "./out.png";
import shield from "./shield.png";
import till from "./till.png";
import transfer from "./transfer.png";
import trend from "./trend.png";
import truck from "./truck.png";
import upload from "./upload.png";
import users from "./users.png";
import vat from "./vat.png";
import wallet from "./wallet.png";

/** The black and gold icon set (generated, then cut into single transparent PNGs), by name. */
export const ICONS = {
  adjust,
  back,
  bank,
  barcode,
  bars,
  bell,
  bill,
  box,
  cheque,
  count,
  gear,
  grid,
  history,
  id,
  inn,
  invoice,
  journal,
  key,
  lock,
  order,
  out,
  shield,
  till,
  transfer,
  trend,
  truck,
  upload,
  users,
  vat,
  wallet,
} as const;

export type IconName = keyof typeof ICONS;
