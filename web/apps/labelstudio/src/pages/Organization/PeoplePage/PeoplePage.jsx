import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { LsPlus } from "../../../assets/icons";
import { Button } from "../../../components";
import { Description } from "../../../components/Description/Description";
import { Input } from "../../../components/Form";
import { HeidiTips } from "../../../components/HeidiTips/HeidiTips";
import { modal } from "../../../components/Modal/Modal";
import { Space } from "../../../components/Space/Space";
import { useAPI } from "../../../providers/ApiProvider";
import { useConfig } from "../../../providers/ConfigProvider";
import { Block, Elem } from "../../../utils/bem";
import { FF_LSDV_E_297, isFF } from "../../../utils/feature-flags";
import { copyText } from "../../../utils/helpers";
import "./PeopleInvitation.scss";
import { PeopleList } from "./PeopleList";
import "./PeoplePage.scss";
import { SelectedUser } from "./SelectedUser";

const InvitationModal = ({ link }) => {
  return (
    <Block name="invite">
      <Input value={link} style={{ width: "100%" }} readOnly />

      <Description style={{ marginTop: 16 }}>
        邀请人员加入您的 Label Studio 实例。您邀请的人员将拥有对您所有项目的完全访问权限。{" "}
        <a
          href="https://labelstud.io/guide/signup.html"
          target="_blank"
          rel="noreferrer"
          onClick={() =>
            __lsa("docs.organization.add_people.learn_more", { href: "https://labelstud.io/guide/signup.html" })
          }
        >
          了解更多信息。
        </a>
        .
      </Description>
    </Block>
  );
};

export const PeoplePage = () => {
  const api = useAPI();
  const inviteModal = useRef();
  const config = useConfig();
  const [selectedUser, setSelectedUser] = useState(null);

  const [link, setLink] = useState();

  const selectUser = useCallback(
    (user) => {
      setSelectedUser(user);

      localStorage.setItem("selectedUser", user?.id);
    },
    [setSelectedUser],
  );

  const setInviteLink = useCallback(
    (link) => {
      const hostname = config.hostname || location.origin;

      setLink(`${hostname}${link}`);
    },
    [config, setLink],
  );

  const updateLink = useCallback(() => {
    api.callApi("resetInviteLink").then(({ invite_url }) => {
      setInviteLink(invite_url);
    });
  }, [setInviteLink]);

  const inviteModalProps = useCallback(
    (link) => ({
      title: "邀请人员",
      style: { width: 640, height: 472 },
      body: () => <InvitationModal link={link} />,
      footer: () => {
        const [copied, setCopied] = useState(false);

        const copyLink = useCallback(() => {
          setCopied(true);
          copyText(link);
          setTimeout(() => setCopied(false), 1500);
          __lsa("organization.add_people.copy_link");
        }, []);

        return (
          <Space spread>
            <Space>
              <Button style={{ width: 170 }} onClick={() => updateLink()}>
                重置链接
              </Button>
            </Space>
            <Space>
              <Button primary style={{ width: 170 }} onClick={copyLink}>
                {copied ? "已复制" : "复制链接"}
              </Button>
            </Space>
          </Space>
        );
      },
      bareFooter: true,
    }),
    [],
  );

  const showInvitationModal = useCallback(() => {
    inviteModal.current = modal(inviteModalProps(link));
    __lsa("organization.add_people");
  }, [inviteModalProps, link]);

  const defaultSelected = useMemo(() => {
    return localStorage.getItem("selectedUser");
  }, []);

  useEffect(() => {
    api.callApi("inviteLink").then(({ invite_url }) => {
      setInviteLink(invite_url);
    });
  }, []);

  useEffect(() => {
    inviteModal.current?.update(inviteModalProps(link));
  }, [link]);

  return (
    <Block name="people">
      <Elem name="controls">
        <Space spread>
          <Space />

          <Space>
            <Button icon={<LsPlus />} primary onClick={showInvitationModal}>
              添加人员
            </Button>
          </Space>
        </Space>
      </Elem>
      <Elem name="content">
        <PeopleList
          selectedUser={selectedUser}
          defaultSelected={defaultSelected}
          onSelect={(user) => selectUser(user)}
        />

        {selectedUser ? (
          <SelectedUser user={selectedUser} onClose={() => selectUser(null)} />
        ) : null}
      </Elem>
    </Block>
  );
};

PeoplePage.title = "People";
PeoplePage.path = "/";
