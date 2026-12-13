import { screen, fireEvent } from "@testing-library/react";
import { expect, it, vi } from "vitest";
import { RoomKindSelect } from "./RoomKindSelect";
import { workspace } from "../test/workspace";

it("reads the vocabulary and maps inheritance to null without offering archived kinds", async () => {
  const change = vi.fn();
  workspace(<RoomKindSelect label="کاربری" value="gym" inherit onChange={change}/>);
  expect(await screen.findByRole("option", {name:"سالن ورزشی"})).toHaveValue("gym");
  expect(screen.queryByRole("option", {name:"قدیمی"})).toBeNull();
  fireEvent.change(screen.getByLabelText("کاربری"), {target:{value:""}});
  expect(change).toHaveBeenCalledWith(null);
});
it("keeps the selected archived label visible but disabled", async () => {
  workspace(<RoomKindSelect label="کاربری" value="old" onChange={() => {}}/>);
  expect(await screen.findByRole("option", {name:/قدیمی/})).toBeDisabled();
});
